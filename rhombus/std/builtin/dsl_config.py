__all__ = ["DSLConfig", "DatapackResourceConfig", "field"]


from dataclasses import Field, dataclass, field, fields as dataclass_fields
from typing import Any, Self, ClassVar, Optional, Callable, Protocol, runtime_checkable, dataclass_transform
import functools

import beet

from rhombus.core import DatapackResource, JSONDict, BeetFile, annotated_fields, fields, make_hashable
from rhombus.runtime import datapack_handler

_ = field()


# TODO: Should RhombusObject and DSLConfig (not DPRC) be the same? Can Density inherit from it?
@runtime_checkable
class RhombusObject(Protocol):

    def compile(self, identifier: str) -> set[tuple[str, BeetFile]]: ...

    def implement(self, dp: beet.DataPack, identifier: str = ...): ... # TODO: apply ... to relevant classes


@dataclass_transform(field_specifiers=(Field, field))
class _DSLConfigMeta(type):
    def __new__(mcls, name: str, bases: tuple[type, ...], ns: dict[str, Any]) -> type:
        cls = super().__new__(mcls, name, bases, ns)
        cls = dataclass(cls, eq=True)
        if "__hash__" not in ns and "DSLConfig" in globals():
            cls.__hash__ = DSLConfig.__hash__
        return cls


class DSLConfig(metaclass=_DSLConfigMeta):
    """The **`DSLConfig`** base class is a helper class for data models.
    
    """
    # This class was introduced to allow datapack resources to have density function fields,
    # while users can use the Density type instead of DensityFunction.
    
    def __hash__(self) -> int:
        return hash((
            type(self),
            tuple(
                (f.name, make_hashable(getattr(self, f.name)))
                for f in dataclass_fields(self)
            ),
        ))

    def build(self) -> Any:
        raise NotImplementedError
    

# TODO: Make this more central. We saw in Aetherial Islands that this is good.
class DatapackResourceConfig[T: DatapackResource](DSLConfig):
    _resource_type: ClassVar[type[T]]
    _reference: str | None = field(default=None, init=False)
    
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
        "**DEVELOPER'S NOTE:** `build` is to be assumed, that the resource is neither a reference nor a named definition."
        raise NotImplementedError
    
    @classmethod
    def refer(cls, identifier: str):
        identifier = "minecraft:" + identifier if ":" not in identifier else identifier
        obj = cls(**{f: None for f in annotated_fields(cls) if f != "_reference"})
        obj._reference = identifier
        return obj
    
    def named(self, identifier: str):
        identifier = "minecraft:" + identifier if ":" not in identifier else identifier
        self._reference = identifier
        return self
    
    @property
    def is_reference(self) -> bool:
        return all(v is None for f, v in fields(self).items()) and self._reference is not None
    
    @property
    def is_named(self) -> bool:
        return not all(v is None for f, v in fields(self).items()) and self._reference is not None
    
    
    @classmethod
    def from_dict(cls, data: JSONDict) -> Self:
        """Creates an instance of the resource from a dictionary."""
        return cls._resource_type.deserialize_toplevel(data)
    
    
    @classmethod
    @datapack_handler
    def from_datapack(cls, dp: beet.DataPack, identifier: str, *, keep_identifier: bool = True) -> Self | None:
        """Extracts an instance of the resource from a Beet datapack.
        
        Parameters: 
            dp (DataPack): A Beet datapack.
            identifier: The identifier of the resource to extract.
            keep_identifier (bool): Whether to keep the identifier for the resource
                under which it was known in the datapack or to use a new generated one.
        """

        identifier = "minecraft:" + identifier if ":" not in identifier else identifier

        file = dp[cls._resource_type.fileclass][identifier]
        if file is None:
            return None

        instance = cls.from_dict(file.data)
        return instance.named(identifier) if keep_identifier else instance
    
    
    def as_dict(self) -> JSONDict:
        "Returns the resource as a serialized dictionary, like it would be found in a resource definition file."
        return self._resource_type.serialize_toplevel()
    
    
    def compile(self, identifier: Optional[str] = None) -> set[tuple[str, BeetFile]]:
        files: set[tuple[str, BeetFile]] = set()

        if identifier is not None:
            identifier = "minecraft:" + identifier if not ":" in identifier else identifier
            self._reference = identifier
        build = self.build()
        
        identifier = build.identifier

        for node in build.inscribed_toplevel_nodes:
            from rhombus import engine
            id = node.identifier
            if id != identifier:
                if node.fileclass is None:
                    raise TypeError(
                        f"Cannot compile Density. Node class '{node.__class__}' is missing class variable 'fileclass'"
                    )
                if id != build.identifier or not id.startswith(engine.IDENTIFIER_PREAMBLE):
                    files.add((id, node.fileclass(node.serialize_toplevel())))

        files.add(
            (
                identifier,
                self._resource_type.fileclass(build.serialize_toplevel()),
            )
        )
        
        return files
    
        
    def implement(self, dp: beet.DataPack, identifier: str) -> None:
        """Implements the Density and all additional required files in a datapack."""

        files = self.compile(identifier)
        for id, file in files:
            dp[id] = file