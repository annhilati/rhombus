__all__ = ["DSLConfig", "DatapackResourceConfig", "field"]


from dataclasses import Field, dataclass, field
from typing import Any, Self, ClassVar, Callable, dataclass_transform
import functools

import beet

from rhombus.core import DatapackResource, JSONDict, annotated_fields, fields
from rhombus.runtime import datapack_handler

_ = field()

@dataclass_transform(field_specifiers=(Field, field))
class _DSLConfigMeta(type):
    def __new__(mcls, name: str, bases: tuple[type, ...], ns: dict[str, Any]) -> type:
        cls = super().__new__(mcls, name, bases, ns)
        return dataclass(cls, eq=True)


# TODO: hashable
class DSLConfig(metaclass=_DSLConfigMeta):
    """The **`DSLConfig`** base class is a helper class for data models.
    
    """
    # This class was introduced to allow datapack resources to have density function fields,
    # while users can use the Density type instead of DensityFunction.
    
    def build(self) -> Any:
        raise NotImplementedError
    
    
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
        
    def build(self) -> T:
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
    