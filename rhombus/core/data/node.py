__all__ = [
    "DatapackNode",
    "TypedDatapackNode",
    "NodeReferenceMixin",
    "NodeUnknownMixin",
    "field",
    "FieldMeta",
    "walk",
    "transform",
    "get_known_datapack_types",
    "serialize_any_toplevel",
    "serialize_any_inline",
    "deserialize_any_toplevel",
    "deserialize_any_inline",
]

from typing import Self, Any, ClassVar, Callable, Union, TypeAliasType, Literal, ForwardRef, dataclass_transform, get_origin, get_args
import functools
import collections.abc
import annotationlib
import types
import dataclasses
import inspect
import copy
import warnings
import builtins

from rhombus.core.utils import JSONValue, JSONDict, BeetFile, Annotation, fields, check_type, annotated_fields, make_hashable
from rhombus.core.environment import RhombusEnvironment, DatapackVersion, VersionString, VersionTuple, get_module_extension_namespace, parse_version_specifier


@dataclasses.dataclass
class FieldMeta:
    added_with: DatapackVersion | VersionString | VersionTuple | types.EllipsisType = ...,
    removed_with: DatapackVersion | VersionString | VersionTuple | types.EllipsisType = ...,
    legacy_keys: dict[DatapackVersion | VersionString | VersionTuple, str] = dataclasses.field(default_factory=dict)
    legacy_types: dict[DatapackVersion | VersionString | VersionTuple, Annotation] = dataclasses.field(default_factory=dict)
    legacy_values: dict[DatapackVersion | VersionString | VersionTuple, Any] = dataclasses.field(default_factory=dict)
    validate: Callable[[Any], bool] | Callable[[Any, Any], bool] | None = None
    dependency_namespace: str = "datapack"

    def get_appropriate_key(self, env: RhombusEnvironment, default: str) -> str:
        for threshold, key in sorted(self.legacy_keys.items(), reverse=False):
            if env._check_version(threshold, namespace=self.dependency_namespace) is False:
                return key
        return default

    def get_appropriate_type(self, env: RhombusEnvironment, default: Annotation) -> Annotation:
        for threshold, typ in sorted(self.legacy_types.items(), reverse=False):
            if env._check_version(threshold, namespace=self.dependency_namespace) is False:
                return typ
        return default

    def is_present(self, env: RhombusEnvironment) -> bool:
        if self.added_with is not ... and env._check_version(self.added_with, namespace=self.dependency_namespace) is False:
            return False
        if self.removed_with is not ... and env._check_version(self.removed_with, namespace=self.dependency_namespace) is True:
            return False
        return True


def field[Node: DatapackNode, Type](
    default: Type=...,
    *,
    added_with: DatapackVersion | VersionString | VersionTuple = ...,
    removed_with: DatapackVersion | VersionString | VersionTuple = ...,
    legacy_keys: dict[DatapackVersion | VersionString | VersionTuple, str] = {},
    legacy_types: dict[DatapackVersion | VersionString | VersionTuple, Annotation] = {},
    legacy_values: dict[DatapackVersion | VersionString | VersionTuple, Type] = {},
    validate: Callable[[Type], bool] | Callable[[Type, Node], bool] | None = None,
    **dataclass_field_kwargs
) -> dataclasses.Field:
    """Declares a field of a `DatapackNode`.
    """
    meta = FieldMeta(added_with=added_with, removed_with=removed_with, legacy_keys=legacy_keys, legacy_types=legacy_types, legacy_values=legacy_values, validate=validate)
    metadata = dataclass_field_kwargs.get("metadata", {})
    metadata["rhombus_meta"] = meta
    dataclass_field_kwargs["metadata"] = metadata
    
    if default is not ...:
        return dataclasses.field(default=default, **dataclass_field_kwargs)
    return dataclasses.field(**dataclass_field_kwargs)


@dataclass_transform(field_specifiers=(dataclasses.Field, dataclasses.field))
class NodeDataclassTransformer(type):
    def __new__(
        mcls: type,
        name: str,
        bases: tuple[type, ...],
        ns: dict[str, Any],
        **kwargs: Any
    ) -> type:
        module_name = ns.get("__module__", "")
        default_ns = get_module_extension_namespace(module_name) or "datapack"
        is_dp = (default_ns == "datapack")
        ns["__rhombus_namespace__"] = default_ns

        versions_kwarg = kwargs.pop("versions", None)
        if versions_kwarg is not None:
            if versions_kwarg is ...:
                versions_kwarg = (..., ...)
            elif isinstance(versions_kwarg, (int, float, str, tuple)) and not (isinstance(versions_kwarg, tuple) and len(versions_kwarg) == 2 and (versions_kwarg[1] is ... or isinstance(versions_kwarg[1], (int, float, str, tuple)))):
                versions_kwarg = (versions_kwarg, ...)
                
            parsed_versions = []
            for v in versions_kwarg:
                if v is not ... and v is not None:
                    parsed_versions.append(parse_version_specifier(v, is_game_version=is_dp))
                else:
                    parsed_versions.append(...)
            ns["__rhombus_versions__"] = tuple(parsed_versions)
            
        for field_name, field_obj in ns.items():
            if isinstance(field_obj, dataclasses.Field) and "rhombus_meta" in field_obj.metadata:
                meta: FieldMeta = field_obj.metadata["rhombus_meta"]
                meta.dependency_namespace = default_ns
                if meta.added_with is not ... and meta.added_with is not None:
                    meta.added_with = parse_version_specifier(meta.added_with, is_game_version=is_dp)
                if meta.removed_with is not ... and meta.removed_with is not None:
                    meta.removed_with = parse_version_specifier(meta.removed_with, is_game_version=is_dp)
                
                new_legacy_keys = {}
                for k, v in meta.legacy_keys.items():
                    k_norm = parse_version_specifier(k, is_game_version=is_dp) if k is not ... else k
                    new_legacy_keys[k_norm] = v
                meta.legacy_keys = new_legacy_keys

                new_legacy_types = {}
                for k, v in meta.legacy_types.items():
                    k_norm = parse_version_specifier(k, is_game_version=is_dp) if k is not ... else k
                    new_legacy_types[k_norm] = v
                meta.legacy_types = new_legacy_types
                
                new_legacy_values = {}
                for k, v in meta.legacy_values.items():
                    k_norm = parse_version_specifier(k, is_game_version=is_dp) if k is not ... else k
                    new_legacy_values[k_norm] = v
                meta.legacy_values = new_legacy_values

        legacy_values_map = {}
        annotations = ns.get("__annotations__")
        if annotations is None and callable(annotate := (ns.get("__annotate_func__") or ns.get("__annotate__"))):
            annotations = annotationlib.call_annotate_function(annotate, format=annotationlib.Format.FORWARDREF)
        annotations = annotations or {}
        for field_name, annotation in annotations.items():
            if "ClassVar" in str(annotation):
                field_obj = ns.get(field_name)
                if isinstance(field_obj, dataclasses.Field) and "rhombus_meta" in field_obj.metadata:
                    meta: FieldMeta = field_obj.metadata["rhombus_meta"]
                    ns[field_name] = field_obj.default
                    if meta.legacy_values:
                        legacy_values_map[field_name] = meta.legacy_values

        user_post_init = ns.get("__post_init__")
        
        def _freeze_field_value(value: Any) -> Any:
            # Unwrap wrapper objects if they are passed in!
            if hasattr(value, "AST"):
                from rhombus.core.data.node import DatapackNode
                if isinstance(value.AST, DatapackNode):
                    value = value.AST

            if isinstance(value, list):
                return tuple(_freeze_field_value(v) for v in value)
            if isinstance(value, tuple):
                return tuple(_freeze_field_value(v) for v in value)
            if isinstance(value, set):
                return frozenset(_freeze_field_value(v) for v in value)
            if isinstance(value, dict):
                return {
                    _freeze_field_value(
                        k
                    ): _freeze_field_value(v)
                    for k, v in value.items()
                }
            return value

        def __post_init__(self):
            if user_post_init is not None:
                user_post_init(self)
            for field in dataclasses.fields(self):
                if field.init:
                    val = getattr(self, field.name)
                    
                    # Automatically deserialize inline-declared DensityFunctions
                    if isinstance(val, (int, float, str)) and "DensityFunction" in str(field.type):
                        from rhombus.core.data.density_function import DensityFunction
                        val = DensityFunction.deserialize_inline(val)
                    
                    if "rhombus_meta" in field.metadata:
                        meta: FieldMeta = field.metadata["rhombus_meta"]
                        
                        if val is not None and meta.validate is not None:
                            sig = inspect.signature(meta.validate)
                            if len(sig.parameters) == 1:
                                if not meta.validate(val):
                                    warnings.warn(f"Validation failed for field '{field.name}' with value {val!r}")
                            elif len(sig.parameters) == 2:
                                if not meta.validate(val, self):
                                    warnings.warn(f"Validation failed for field '{field.name}' with value {val!r} against node {self!r}")

                    # Type checking
                    hints = getattr(self.__class__, "__rhombus_type_hints__", None)
                    if hints is None:
                        hints = annotated_fields(self.__class__)
                        self.__class__.__rhombus_type_hints__ = hints

                    if field.name in hints:
                        expected_type = hints[field.name]
                        is_present = True
                        if "rhombus_meta" in field.metadata:
                            meta: FieldMeta = field.metadata["rhombus_meta"]
                            from rhombus.runtime import rho
                            is_present = meta.is_present(rho)
                            expected_type = meta.get_appropriate_type(rho, expected_type)

                        from rhombus.core.deferred import Deferred
                        if (
                            is_present
                            and not getattr(self, "is_reference", False)
                            and not isinstance(val, Deferred)
                            and not check_type(val, expected_type)
                        ):
                            warnings.warn(f"Type mismatch in '{self.__class__.__name__}.{field.name}': Expected {expected_type}, got {type(val).__name__} ({val!r})")

                    # Freeze the node value (e.g. lists/dicts) to ensure immutability
                    object.__setattr__(self, field.name, _freeze_field_value(val))

        ns["__post_init__"] = __post_init__
        cls: DatapackNode = super().__new__(mcls, name, bases, ns)

        init = kwargs.pop("init", True)

        if init:
            cls = dataclasses.dataclass(cls, init=True, repr=False, eq=False)

            original_init = cls.__init__
            
            sig = inspect.signature(original_init, annotation_format=annotationlib.Format.FORWARDREF)

            def __init__(self, *args, **kwargs):
                bound = sig.bind_partial(self, *args, **kwargs)
                bound.apply_defaults()
                
                final_kwargs = bound.arguments
                final_kwargs.pop("self", None)
                
                # Fill missing arguments with None so original_init doesn't crash
                for param_name in list(sig.parameters.keys())[1:]:
                    if param_name not in final_kwargs:
                        final_kwargs[param_name] = None
                
                # Temporarily disable freezing so original_init can set attributes
                object.__setattr__(self, "_rhombus_frozen", False)
                
                original_init(self, **final_kwargs)
                
                # Freeze the object again after initialization
                object.__setattr__(self, "_rhombus_frozen", True)

            cls.__init__ = __init__


        cls.__rhombus_legacy_values__ = legacy_values_map
        
        rhombus_fields = {}
        try:
            for f in dataclasses.fields(cls):
                if "rhombus_meta" in f.metadata:
                    rhombus_fields[f.name] = f.metadata["rhombus_meta"]
        except TypeError:
            pass
        cls.__rhombus_fields__ = rhombus_fields

        if (
            "TypedDatapackNode" in globals()
            and issubclass(cls, TypedDatapackNode)
            and cls is not TypedDatapackNode
            and TypedDatapackNode not in cls.__bases__
            and hasattr(cls, "id")
        ):
            cls._registry_root.register_type(cls)

        return cls


class DatapackNode(metaclass=NodeDataclassTransformer, versions=(..., ...)):
    """Base class that defines common behaviour for all datapack nodes
    in the abstract syntax tree of datapack data.

    Fields can be declared just like in regular dataclasses.
    """

    __dataclass_fields__:      ClassVar[dict[str, dataclasses.Field]]
    __dataclass_params__:      ClassVar[Any]
    __match_args__:            ClassVar[tuple[str, ...]]
    __rhombus_versions__:      ClassVar[tuple[DatapackVersion | VersionString | VersionTuple, DatapackVersion | VersionString | VersionTuple | types.EllipsisType] | None]
    __rhombus_namespace__:     ClassVar[str]
    __rhombus_legacy_values__: ClassVar[dict[str, dict[DatapackVersion | VersionString | VersionTuple, Any]]]
    __rhombus_fields__:        ClassVar[dict[str, FieldMeta]]
    
    _rhombus_frozen: ClassVar[bool]

    fileclass: ClassVar[type[BeetFile] | None] # TODO: I feel like we need to add another intermediate base class for this so it is either undefined or set but not None

    def __init__(self, *args, **kwargs):
        raise NotImplementedError(
            "Only subclasses of 'DatapackNode' can be instantiated directly, not 'DatapackNode' itself"
        )

    def __setattr__(self, name: str, value: Any) -> None:
        if getattr(self, "_rhombus_frozen", False) and name != "reference":
            raise dataclasses.FrozenInstanceError(f"cannot assign to field '{name}'")
        object.__setattr__(self, name, value)
   

    def __repr__(self) -> str:
        return (
            type(self).__name__
            + "("
            + ", ".join(
                [
                    param + "=" + value.__repr__()
                    for param, value in self.fields.items()
                    if self.__dataclass_fields__[param].default != value
                ]
            )
            + ")"
        )

    def __eq__(self, other) -> bool:
        if self is other:
            return True
        if isinstance(other, type(self)):
            return self.fields == other.fields
        return False

    def __hash__(self) -> int:
        h = getattr(self, "_cached_hash", None)
        if h is None:
            h = hash((self.__class__, make_hashable(self.fields)))
            object.__setattr__(self, "_cached_hash", h)
        return h

    def __copy__(self) -> Self:
        return self.__class__(**self.fields)

    def __deepcopy__(self, memo: dict[int, Any]) -> Self:
        new_fields = {
            name: copy.deepcopy(value, memo) for name, value in self.fields.items()
        }
        return self.__class__(**new_fields)

    @property
    def fields(self) -> dict[str, Any]:
        "The fields of this node as a dictionary."
        return fields(self)


    # ======// Serialization //===================================================================//

    @property
    def inscribed_toplevel_nodes(self) -> set["DatapackNode"]:
        """All nodes defined inside the abstract syntax tree of this node, that
        require a separate file when compiling. This will never include this node itself.
        """

        def _collect_inscribed_toplevel_nodes(value: Any) -> set["DatapackNode"]:
            nodes = set()
            if isinstance(value, DatapackNode):
                nodes |= value.inscribed_toplevel_nodes
            elif isinstance(value, dict):
                for key, item in value.items():
                    nodes |= _collect_inscribed_toplevel_nodes(key)
                    nodes |= _collect_inscribed_toplevel_nodes(item)
            elif isinstance(value, (list, tuple, set, frozenset)):
                for item in value:
                    nodes |= _collect_inscribed_toplevel_nodes(item)
            return nodes

        nodes = set()
        for value in self.fields.values():
            nodes |= _collect_inscribed_toplevel_nodes(value)
        return nodes


    @functools.cached_property
    def identifier(self) -> str:
        """Resource identifier of this node."""
        from rhombus import engine
        return engine.generate_identifier(self.serialize_toplevel())

    def serialize_toplevel(self) -> JSONDict:
        """Serializes the node's data into a JSON dictionary."""
        from rhombus.runtime import rho

        active_env = rho
        result: JSONDict = {}
        node_label = getattr(self, "id", self.__class__.__name__)

        for parameter, value in self.fields.items():
            if value is None:
                continue

            json_key = parameter
            if (meta := self.__class__.__rhombus_fields__.get(parameter)):
                if not meta.is_present(active_env):
                    continue
                json_key = meta.get_appropriate_key(active_env, default=parameter)
                if meta.validate:
                    sig = inspect.signature(meta.validate)
                    if len(sig.parameters) == 1:
                        if not meta.validate(value):
                            warnings.warn(f"Validation failed for field '{parameter}' of '{node_label}'")
                    elif len(sig.parameters) == 2:
                        if not meta.validate(value, self):
                            warnings.warn(f"Validation failed for field '{parameter}' of '{node_label}'")

            result[json_key] = serialize_any_inline(value)

        return result

    def serialize_inline(self) -> JSONValue:
        """Serializes the node's data into JSON.

        **NOTE:** For most node types, this will be the same as `~.serialize_toplevel()`,
        but for nodes, that cannot be defined inline, a string reference is returned.
        In that case, the actual data is not included. To retrieve the data,
        use `~.inscribed_toplevel_nodes`.
        """
        return self.serialize_toplevel()

    @classmethod
    def deserialize_toplevel(cls, data: JSONDict) -> Self:
        """Creates an instance of this node class from a JSON dictionary."""
        from rhombus.runtime import rho

        fields = annotated_fields(cls)
        node_label = getattr(cls, "id", cls.__name__)
        kwargs = {}

        for parameter, tp in fields.items():
            meta: FieldMeta | None = cls.__rhombus_fields__.get(parameter)
            json_key = meta.get_appropriate_key(rho, default=parameter) if meta else parameter

            found_key = None
            if json_key in data:
                found_key = json_key
            else:
                possible_keys = [parameter]
                if meta and meta.legacy_keys:
                    possible_keys.extend(meta.legacy_keys.values())
                for pk in possible_keys:
                    if pk in data:
                        found_key = pk
                        warnings.warn(
                            f"Expected key '{json_key}' not found in JSON for '{node_label}'. "
                            f"Falling back to alternative key '{pk}'."
                        )
                        break

            if found_key is not None:
                val = deserialize_any_inline(data[found_key], tp)
                if meta and meta.validate and val is not None:
                    sig = inspect.signature(meta.validate)
                    if len(sig.parameters) == 1:
                        if not meta.validate(val):
                            warnings.warn(f"Validation failed for field '{parameter}' of '{node_label}'")
                kwargs[parameter] = val

        return cls(**kwargs)

    @classmethod
    def deserialize_inline(cls, data: JSONValue):
        """Creates an instance of this node class from a JSON dictionary."""
        return cls.deserialize_toplevel(data)


class NodeReferenceMixin[T: DatapackNode]:
    """Shared behaviour for AST reference nodes (`DensityFunction.Reference`, `MaterialRule.Reference`, etc.)."""

    target: str
    definition: T | None = None

    def __post_init__(self) -> None:
        root = getattr(self.__class__, "_registry_root", DatapackNode)
        if not isinstance(self.target, str) or not self.target:
            raise ValueError("Reference must have a target of type str defined")
        if self.definition is not None and not isinstance(self.definition, root):
            raise TypeError(
                f"Reference definition must be a {root.__name__} or None, got {type(self.definition).__name__}"
            )

    @property
    def identifier(self) -> str:
        return self.target

    @classmethod
    def deserialize_inline(cls, data: str) -> Self:
        if not isinstance(data, str):
            raise TypeError(f"Cannot deserialize Reference from type '{type(data).__name__}'")
        target = "minecraft:" + data if ":" not in data else data
        root: type[T] = getattr(cls, "_registry_root", cls)

        from rhombus import runtime
        dp = runtime.rho.datapack
        if dp is not None and (f := dp[root.fileclass].get(target)) is not None:
            if runtime.rho.deserialize_references_inline:
                return root.deserialize_toplevel(f.data)
            return cls(target, root.deserialize_toplevel(f.data))

        return cls(target)

    def _supports_standalone_files(self) -> bool:
        return getattr(self.__class__, "fileclass", None) is not None

    def _serialize_unresolved(self) -> JSONDict:
        raise ValueError(
            f"Cannot serialize unresolved Reference '{self.target}' at top-level without a definition."
        )

    def serialize_toplevel(self) -> JSONDict:
        if self.definition is not None:
            return self.definition.serialize_toplevel()
        return self._serialize_unresolved()

    def serialize_inline(self) -> str | JSONDict:
        if self.definition is not None and not self._supports_standalone_files():
            return self.definition.serialize_toplevel()
        return self.target

    @property
    def inscribed_toplevel_nodes(self) -> set[DatapackNode]:
        nodes: set[DatapackNode] = set()
        if self.definition is not None:
            if self._supports_standalone_files():
                nodes.add(self)  # type: ignore[arg-type]
            nodes |= self.definition.inscribed_toplevel_nodes
        return nodes

    def __repr__(self) -> str:
        if self.definition is None:
            return '"' + self.identifier + '"'
        return (
            "Reference("
            + self.identifier.__repr__()
            + ", definition="
            + self.definition.__repr__()
            + ")"
        )


class NodeUnknownMixin:
    """Shared behaviour for fallback `Unknown` AST nodes (`DensityFunction.Unknown`, `MaterialRule.Unknown`, etc.)."""

    id: str
    data: JSONDict

    @classmethod
    def deserialize_toplevel(cls, data: JSONDict) -> Self:
        return cls(data["type"], {k: v for k, v in data.items() if k != "type"})

    def serialize_toplevel(self) -> JSONDict:
        return self.data | {"type": self.id}

    def serialize_inline(self) -> JSONDict:
        return self.serialize_toplevel()


class TypedDatapackNode(DatapackNode, init=False):
    """Base class for polymorphic `DatapackNode` families discriminated by a JSON `"type"` key.

    Each direct subclass of `TypedDatapackNode` (such as `DensityFunction`, `MaterialRule`,
    or `MaterialCondition`) receives its own isolated `_type_registry`, `Reference`, and `Unknown`
    subclasses. Concrete subclasses with an `id: ClassVar[str]` attribute are automatically
    registered under their family root.
    """

    id: ClassVar[str]
    _type_registry: ClassVar[dict[str, type[Self]]]
    _registry_root: ClassVar[type["TypedDatapackNode"]]
    Reference: ClassVar[type[NodeReferenceMixin[Self]]]
    Unknown: ClassVar[type[NodeUnknownMixin]]

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if TypedDatapackNode in cls.__bases__:
            cls._type_registry = {}
            cls._registry_root = cls
            cls.Reference = type(
                "Reference",
                (NodeReferenceMixin, cls),
                {
                    "__module__": cls.__module__,
                    "__annotations__": {"target": str, "definition": cls | None},
                    "definition": None,
                    "__post_init__": NodeReferenceMixin.__post_init__,
                },
            )
            cls.Unknown = type(
                "Unknown",
                (NodeUnknownMixin, cls),
                {
                    "__module__": cls.__module__,
                    "__annotations__": {"id": str, "data": JSONDict},
                },
            )

    @classmethod
    def register_type(cls, node_cls: type["TypedDatapackNode"]) -> None:
        """Registers `node_cls` (and any legacy `id` values) on this family's registry."""
        root = getattr(cls, "_registry_root", cls)
        if not hasattr(node_cls, "id"):
            return
        ids = [getattr(node_cls, "id")]
        legacy = getattr(node_cls, "__rhombus_legacy_values__", {})
        if "id" in legacy:
            ids.extend(legacy["id"].values())
        for fid in ids:
            if fid:
                root._type_registry[fid] = node_cls

    def serialize_toplevel(self) -> JSONDict:
        from rhombus.runtime import rho

        type_id = self.id
        if (legacy_values := self.__class__.__rhombus_legacy_values__.get("id")):
            ns = self.__class__.__rhombus_namespace__
            for threshold, val in sorted(legacy_values.items(), reverse=False):
                if rho._check_version(threshold, namespace=ns) is False:
                    type_id = val
                    break

        return {"type": type_id} | super().serialize_toplevel()

    @classmethod
    def _on_unknown_type(cls, type_id: str, data: JSONDict) -> Self:
        warnings.warn(
            f"Could not deserialize {cls.__name__} with type '{type_id}' from dictionary "
            f"because no {cls.__name__} class with that id is defined. "
            "An 'Unknown' type instance was created instead, containing the raw data."
        )
        return cls.Unknown.deserialize_toplevel(data)

    @classmethod
    def deserialize_toplevel(cls, data: JSONDict) -> Self:
        root = getattr(cls, "_registry_root", None)
        if root is not None and cls is root:
            if not isinstance(data, dict):
                raise TypeError(
                    f"Cannot deserialize {cls.__name__} from type '{type(data).__name__}' at top level"
                )
            type_field: str | None = data.get("type")
            if type_field is None:
                raise ValueError(
                    f"Cannot deserialize {cls.__name__} from dictionary without key 'type'"
                )
            if ":" not in type_field:
                type_field = "minecraft:" + type_field

            target_class = cls._type_registry.get(type_field)
            if target_class is None:
                return cls._on_unknown_type(type_field, data)

            return target_class.deserialize_toplevel(data)

        return super().deserialize_toplevel(data)


def get_known_datapack_types() -> dict[str, Any]:
    """Dynamically returns a mapping of built-in types and all subclasses of DatapackNode.

    This is used to dynamically resolve string annotations and forward references
    without hardcoding any specific domain or standard library types.
    """
    types_map: dict[str, Any] = {
        name: getattr(builtins, name)
        for name in dir(builtins)
        if isinstance(getattr(builtins, name), type)
    }
    types_map["None"] = type(None)
    types_map["Any"] = Any

    queue = [DatapackNode]
    while queue:
        curr = queue.pop(0)
        types_map[curr.__name__] = curr
        queue.extend(curr.__subclasses__())

    return types_map


# ======// Traversing //=========================================================================//

def walk(node: DatapackNode | Any) -> collections.abc.Iterator[DatapackNode]:
    """Yields all DatapackNode in the tree recursively (top-down)."""

    if isinstance(node, DatapackNode):
        yield node
        for value in node.fields.values():
            yield from walk(value)
    elif isinstance(node, (list, tuple, set, frozenset)):
        for item in node:
            yield from walk(item)
    elif isinstance(node, dict):
        for k, v in node.items():
            yield from walk(k)
            yield from walk(v)


def transform[T](node: DatapackNode | T, func: Callable[[DatapackNode], DatapackNode]) -> DatapackNode | T:
    """Traverses a DatapackNode's AST and applies a given function to each node.
    This creates a new tree if any child node is modified, while preserving nodes that are unchanged.
    """
    if isinstance(node, DatapackNode):
        changes = {}
        for field_name, child_value in node.fields.items():
            new_child_value = transform(child_value, func)
            if new_child_value is not child_value:
                changes[field_name] = new_child_value

        if changes:
            # Create a new instance with the transformed children
            new_node = copy.copy(node)
            object.__setattr__(new_node, "_rhombus_frozen", False)
            for k, v in changes.items():
                object.__setattr__(new_node, k, v)
            object.__setattr__(new_node, "_rhombus_frozen", True)
            node = new_node
            
        return func(node)

    elif isinstance(node, list):
        new_list = [transform(item, func) for item in node]
        return new_list if new_list != node else node

    elif isinstance(node, tuple):
        new_tuple = tuple(transform(item, func) for item in node)
        return new_tuple if new_tuple != node else node
        
    elif isinstance(node, set):
        new_set = {transform(item, func) for item in node}
        return new_set if new_set != node else node
        
    elif isinstance(node, frozenset):
        new_frozenset = frozenset(transform(item, func) for item in node)
        return new_frozenset if new_frozenset != node else node

    elif isinstance(node, dict):
        new_dict = {transform(k, func): transform(v, func) for k, v in node.items()}
        return new_dict if new_dict != node else node

    return node


# ======// Serialization //======================================================================//

def serialize_any_toplevel[T](o: T) -> JSONValue:
    """Serializes an object to a JSON value while using
    DatapackNode's top-level serialization procedure.
    """

    if isinstance(o, DatapackNode):
        return o.serialize_toplevel()

    # Correct me if I'm wrong but there aren't any other valid cases?
    raise NotImplementedError(
        "serialize_any_toplevel() was called with a value of a type that is not 'DatapackNode' "
        "This is unexpected and unknown how to handle."
    )


def serialize_any_inline[T](o: T) -> JSONValue:
    """Serializes an object to a JSON value while using
    DatapackNode's inline serialization procedure.
    """

    if isinstance(o, DatapackNode):
        return o.serialize_inline()

    elif isinstance(o, (list, set, tuple)):
        return list(serialize_any_inline(m) for m in o)

    elif isinstance(o, dict):
        return {serialize_any_inline(k): serialize_any_inline(v) for k, v in o.items()}

    return o  # Other JSONValues should be fine literally


def deserialize_any_toplevel[T](v: Any, t: type[T]) -> T:
    """Deserializes a value (like a JSON dictionary) as a specific type
    while using DatapackNode's top-level deserialization procedure.
    """
    return _deserialize_any(v, t, top_level=True)


def deserialize_any_inline[T](v: Any, t: type[T]) -> T:
    """Deserializes a value (like a JSON dictionary) as a specific type
    while using DatapackNode's inline deserialization procedure.
    """
    return _deserialize_any(v, t, top_level=False)


def _deserialize_any[T](v: Any, t: type[T], *, top_level: bool) -> T:
    if isinstance(t, (str, ForwardRef)):
        type_str = t.__forward_arg__ if isinstance(t, ForwardRef) else t
        types_map = get_known_datapack_types()
        resolved = types_map.get(type_str)
        if resolved is None:
            try:
                resolved = eval(type_str, types_map)
            except Exception:
                resolved = None
        if resolved is not None:
            return _deserialize_any(v, resolved, top_level=top_level)

    origin = get_origin(t)

    if origin is None:
        if isinstance(t, TypeAliasType):
            return _deserialize_any(v, t.__value__, top_level=top_level)

        if isinstance(t, type):
            if issubclass(t, DatapackNode):
                if top_level:
                    return t.deserialize_toplevel(v)
                return t.deserialize_inline(v)

            if t is str:
                return str(v)
            if t is int:
                return int(v)
            if t is float:
                return float(v)
            if t is bool:
                return bool(v)
            if t is type(None):
                if v is None:
                    return None
                raise ValueError(f"Expected None, got {v!r}")

        if t is Any:
            return v

        raise ValueError(f"No deserialization procedure for target type '{t}' known")

    args = get_args(t)

    if origin is Literal:
        if v in args:
            return v
        raise ValueError(
            f"Value {v!r} is not one of the allowed Literal values {args!r}"
        )

    if origin in (list, set):
        inner_t = args[0] if len(args) == 1 else Union[*args]
        items = [_deserialize_any(m, inner_t, top_level=False) for m in v]
        return origin(items)

    if origin is tuple:
        if len(args) == 2 and args[1] is Ellipsis:
            inner_t = args[0]
            return tuple(_deserialize_any(m, inner_t, top_level=False) for m in v)
        return tuple(
            _deserialize_any(m, arg, top_level=False) for m, arg in zip(v, args)
        )

    if origin in (Union, types.UnionType):
        for arg in args:
            if arg is type(None) and v is None:
                return None
            if isinstance(arg, type) and isinstance(v, arg):
                try:
                    return _deserialize_any(v, arg, top_level=top_level)
                except Exception:
                    pass

        for arg in args:
            try:
                return _deserialize_any(v, arg, top_level=top_level)
            except Exception:
                continue

        raise ValueError(f"Cannot deserialize {v!r} into {t!r}")

    if origin is dict:
        kt, vt = args
        return {
            _deserialize_any(k, kt, top_level=False): _deserialize_any(
                val, vt, top_level=False
            )
            for k, val in v.items()
        }

    raise ValueError(f"No deserialization procedure for target type '{t}' known")
