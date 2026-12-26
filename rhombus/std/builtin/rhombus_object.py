__all__ = ["RhombusObject", "DatapackNodeConfig", "DatapackResourceConfig", "field"]

from collections.abc import Iterator
from graphlib import TopologicalSorter
from typing import Any, Self, ClassVar, Callable, dataclass_transform
from dataclasses import field # re-export
import dataclasses
import functools

import beet

from rhombus.core.models import DatapackNode, DatapackResource, DensityFunction, Reference
from rhombus.core.utils import JSONDict, BeetFile, annotated_fields, fields, make_hashable
from rhombus import runtime


def _namespaced(identifier: str) -> str:
    return identifier if ":" in identifier else "minecraft:" + identifier


def _density_dependencies(value: Any) -> Iterator[str]:
    """Direct edges only. A referenced definition belongs to a different file."""
    if isinstance(value, Reference):
        yield _namespaced(value.target)
    elif isinstance(value, DatapackResource):
        return
    elif isinstance(value, DatapackNode):
        for name, child in value.fields.items():
            meta = value.__rhombus_fields__.get(name)
            if meta is None or meta.is_present(runtime.rho):
                yield from _density_dependencies(child)
    elif isinstance(value, dict):
        for key, child in value.items():
            yield from _density_dependencies(key)
            yield from _density_dependencies(child)
    elif isinstance(value, (tuple, list, set, frozenset)):
        for child in value:
            yield from _density_dependencies(child)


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

        Raises:
            ValueError: If definitions conflict, density references form a cycle,
                or the root resource has no definition.
        """
        from rhombus import engine

        root = self.build()
        if identifier is ...:
            identifier = root.identifier
        identifier = _namespaced(identifier)

        if isinstance(root, DatapackResource) and root.is_reference:
            raise ValueError(f"Cannot compile external resource '{root.identifier}' without a definition")

        # A noise and its sampler may legitimately share an identifier.
        files: dict[tuple[type[BeetFile], str], BeetFile] = {}
        dependencies = TopologicalSorter()

        def emit(node: DatapackNode, name: str) -> None:
            if getattr(node, "fileclass", None) is None:
                raise TypeError(f"Missing fileclass for {type(node).__name__}")
            name = _namespaced(name)
            key = (node.fileclass, name)
            data = node.serialize_toplevel()
            if key in files:
                if files[key].data != data:
                    raise ValueError(f"Conflicting definitions for {node.fileclass.__name__} '{name}'")
                return
            files[key] = node.fileclass(data)
            if isinstance(node, DensityFunction):
                # Top-level references serialize their definitions directly.
                while isinstance(node, Reference) and node.definition is not None:
                    node = node.definition
                dependencies.add(name, *_density_dependencies(node))

        emit(root, identifier)
        for node in root.inscribed_toplevel_nodes:
            # An explicit output name replaces the generated name of the root.
            if node is root and (
                node.identifier == identifier or node.identifier.startswith(engine.IDENTIFIER_PREAMBLE)
            ):
                continue
            emit(node, node.identifier)

        dependencies.prepare()  # Reject cycles before implement() writes any files.
        return {(name, file) for (_, name), file in files.items()}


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