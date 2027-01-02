__all__ = ["RhombusObject", "DeferredASTObject", "DatapackNodeConfig", "DatapackResourceConfig", "field"]

from typing import Any, Self, ClassVar, Callable, dataclass_transform, get_args, get_origin
from dataclasses import field # re-export
import dataclasses
import functools

import beet

from rhombus.core.deferred import Deferred
from rhombus.core.data import DatapackNode, DatapackResource, TypedDatapackNode
from rhombus.core.utils import JSONDict, BeetFile, annotated_fields, fields, make_hashable
from rhombus import runtime


class RhombusObject:
    """Base class for types that can be compiled to datapack files for the Beet framework.
    
    ## Required Method Implementations
        **build** : *Self -> DatapackNode*
        Builds a `DatapackNode` from the `RhombusObject`.
        
        **named** : *(Self, str) -> Self*
        Assigns an identifier to the `RhombusObject`.
    """
    
    def build(self) -> DatapackNode:
        """Builds a `DatapackNode` from the object."""
        raise NotImplementedError
    
    def named(self, identifier: str, /) -> Self:
        """Assigns an identifier to this resource under which it will be located in the datapack when implemented."""
        raise NotImplementedError

    def compile(self, identifier: str = ...) -> set[tuple[str, BeetFile]]:
        """Compiles the object and all its dependencies to datapack file for the Beet framework.
        
        **TIP:** To use file data without the Beet framework, see the `BeetFile` protocol.
        """
        from rhombus import engine
        
        files: set[tuple[str, BeetFile]] = set()

        if identifier is not ...:
            identifier = "minecraft:" + identifier if not ":" in identifier else identifier
        build = self.build()
        
        if identifier is ...:
            identifier = build.identifier

        for node in build.inscribed_toplevel_nodes:
            
            id = node.identifier
            if id != identifier:
                if node.fileclass is None:
                    raise TypeError(f"Cannot compile Density. Node class '{node.__class__}' is missing class variable 'fileclass'") # Do we really need to except this case?
                if id != build.identifier or not id.startswith(engine.IDENTIFIER_PREAMBLE): # What does this check do?
                    files.add((id, node.fileclass(node.serialize_toplevel())))

        files.add(
            (
                identifier,
                build.fileclass(build.serialize_toplevel()),
            )
        )
        
        return files


    def implement(self, dp: beet.DataPack, identifier: str = ...) -> None:
        """Implements the object and all its dependencies in a Beet datapack.
        
        Parameters:
            dp (DataPack): A Beet datapack.
            identifier (str): Optional identifier under which the resource will be located in the datapack.
                If ommitted, a deterministically generated identifier will be used.
        """

        files = self.compile(identifier)
        for id, file in files:
            dp[id] = file
            
    
    def as_dict(self) -> JSONDict:
        return self.build().serialize_toplevel()
  

class DeferredASTObject[T: TypedDatapackNode](RhombusObject):
    """Base class for DSL wrapper types holding a `Deferred[T]` AST (`Density`, `Material`, etc.)."""

    _node_type: ClassVar[type[TypedDatapackNode]]
    AST: Deferred[T]

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        for base in getattr(cls, "__orig_bases__", ()):
            if get_origin(base) is DeferredASTObject:
                args = get_args(base)
                if args and isinstance(args[0], type):
                    cls._node_type = args[0]
                    break

    def __repr__(self) -> str:
        return self.AST.__repr__()

    def __hash__(self) -> int:
        return hash(self.AST)

    def _prepare_for_reference(self, built: T) -> T:
        return built

    def named(self, identifier: str, /) -> Self:
        """Specifies the resource identifier with which this object will be compiled."""
        if not isinstance(identifier, str):
            raise TypeError("identifier has to be of string type")
        identifier = "minecraft:" + identifier if ":" not in identifier else identifier
        node_type = self._node_type

        def build_reference() -> T:
            built = self._prepare_for_reference(self.build())
            return node_type.Reference(identifier, definition=built)  # type: ignore[return-value]

        return type(self)(
            Deferred.fabricate(build_reference, repr=lambda _n: f'{self!r}.named("{identifier}")')
        )

    def build(self) -> T:
        return self.AST.build()

    @classmethod
    def from_dict(cls, data: JSONDict) -> Self:
        """Creates an instance from a serialized dictionary."""
        node_type = cls._node_type
        return cls(Deferred.fabricate(lambda: node_type.deserialize_toplevel(data)))

    @classmethod
    @runtime.datapack_handler
    def from_datapack(cls, dp: beet.DataPack, identifier: str) -> Self | None:
        """Creates an instance from a Beet datapack resource."""
        identifier = "minecraft:" + identifier if ":" not in identifier else identifier
        fileclass = getattr(cls._node_type, "fileclass", None)
        if fileclass is None:
            raise TypeError(f"{cls._node_type.__name__} does not define a 'fileclass'.")
        file = dp[fileclass].get(identifier)
        if file is None:
            return None
        return cls.from_dict(file.data)


@dataclass_transform(field_specifiers=(dataclasses.Field, dataclasses.field))
class _DSLConfigMeta(type):
    def __new__(mcls, name: str, bases: tuple[type, ...], ns: dict[str, Any]) -> type:
        cls = super().__new__(mcls, name, bases, ns)
        cls = dataclasses.dataclass(cls, eq=True)
        if "__hash__" not in ns and "DatapackNodeConfig" in globals():
            cls.__hash__ = DatapackNodeConfig.__hash__
        return cls


class DatapackNodeConfig(metaclass=_DSLConfigMeta):
    """Base class for types that represent a `DatapackNode`.
    
    Fields can be declared just like in regular dataclasses.
    
    ## Required Method Implementations
        **build** : *Self -> DatapackNode*
        Builds a `DatapackNode` from the `DatapackNodeConfig`.
    """
    # This class was introduced to allow datapack resources to have density function fields,
    # while users can use the Density type instead of DensityFunction.
    
    def build(self) -> DatapackNode:
        """Builds a `DatapackNode` from the configuration."""
        raise NotImplementedError
    
    def __hash__(self) -> int:
        return hash((
            type(self),
            tuple(
                (f.name, make_hashable(getattr(self, f.name)))
                for f in dataclasses.fields(self)
            ),
        ))
    

class DatapackResourceConfig[T: DatapackResource](RhombusObject, DatapackNodeConfig):
    """Base class for types that specifically represent a `DatapackResource` in a way that is not limited to a pure data model.
    Also handles naming and referencing for datapack resources.
    
    Fields can be declared just like in regular dataclasses.
    
    ## Required Method Implementations
        **build** : *Self -> DatapackResource*
        Builds a `DatapackResource` from the `DatapackResourceConfig`.
            When implementing, assume that the resource to be built is neither a reference nor a named definition.
        
    ## Inherits from
        **RhombusObject** : to adopt logic for compiling to files for the Beet framework.
        **DatapackNodeConfig** : to adopt automatic dataclass transformation.
    """
    _resource_type: ClassVar[type[T]]
    _reference: str | None = dataclasses.field(default=None, init=False)
    
    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)

        raw_build: Callable[[Self], T] = cls.__dict__.get("build")
        if raw_build is not None:
            
            @functools.wraps(raw_build)
            def wrapped_build(self: DatapackResourceConfig[T]) -> T:
                if self.is_reference:
                    return self._resource_type.refer(self._reference)
                res = raw_build(self)
                if self.is_named:
                    return res.named(self._reference)
                return res

            cls.build = wrapped_build
        
    def build(self) -> DatapackResource: # -> T is useless here
        raise NotImplementedError
    
    @classmethod
    def refer(cls, identifier: str):
        """Creates a reference to an externally provided resource."""
        identifier = "minecraft:" + identifier if ":" not in identifier else identifier
        obj = cls(**{f: None for f in annotated_fields(cls) if f != "_reference"})
        obj._reference = identifier
        return obj
    
    def named(self, identifier: str, /):
        """Assignes an identifier to this resource under which it will be located in the datapack when implemented."""
        identifier = "minecraft:" + identifier if ":" not in identifier else identifier
        self._reference = identifier
        return self
    
    
    @property
    def is_reference(self) -> bool:
        """Whether this resource is a reference to an externally provided resource, without definition."""
        return all(v is None for f, v in fields(self).items()) and self._reference is not None
    
    @property
    def is_named(self) -> bool:
        """Whether this resource is assigned an identifier, but is also defined."""
        return not all(v is None for f, v in fields(self).items()) and self._reference is not None
    
    
    @classmethod
    def from_dict(cls, data: JSONDict) -> Self:
        """Creates an instance of the resource from a dictionary."""
        return cls._resource_type.deserialize_toplevel(data)
    
    
    @classmethod
    @runtime.datapack_handler
    def from_datapack(cls, dp: beet.DataPack, identifier: str, *, keep_identifier: bool = True) -> Self | None:
        """Creates an instance of the resource from a Beet datapack.
        
        Parameters:
            dp (DataPack): A Beet datapack.
            identifier (str): The identifier of the resource to extract.
            keep_identifier (bool): Whether to keep the identifier for the resource
                under which it was known in the datapack or to use a new deterministically generated one.
        """

        identifier = "minecraft:" + identifier if ":" not in identifier else identifier

        file = dp[cls._resource_type.fileclass][identifier]
        if file is None:
            return None

        instance = cls.from_dict(file.data)
        return instance.named(identifier) if keep_identifier else instance  