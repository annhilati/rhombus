__all__ = ["DatapackResource"]


from typing import ClassVar, Self, Any
from dataclasses import field
import copy

from rhombus.core.node import (
    DatapackNode,
    deserialize_any_inline,
    serialize_any_inline,
)
from rhombus.core.utils import (
    JSONDict,
    BeetFile,
    annotated_fields,
)
from rhombus.runtime import rho


class DatapackResource(DatapackNode):
    """The **`DatapackResource`** base class implements functionality for nodes
    in the abstract syntax tree of Rhombus that resemble files that are provided
    by a datapack and cannot be defined inside of a density function, but must be
    referenced.

    [Rhombus Documentation Reference](https://annhilati.github.io/rhombus/devs/abstraction/)
    """

    fileclass: ClassVar[type[BeetFile]]
    _reference: str | None = field(init=False, default=None)


    def __eq__(self, other) -> bool:
        if not isinstance(other, type(self)):
            return False
        return self.identifier == other.identifier


    @property
    def is_reference(self) -> bool:
        return (
            all(v is None for f, v in self.fields.items() if f != "_reference")
            and self._reference is not None
        )


    def __copy__(self) -> Self:
        if self.is_reference:
            return self.refer(self._reference)
        return self.__class__(**self.fields)


    def __deepcopy__(self, memo: dict[int, Any]) -> Self:
        if self._reference is not None:
            return self.refer(self._reference)
        new_fields = {
            name: copy.deepcopy(value, memo) for name, value in self.fields.items()
        }
        return self.__class__(**new_fields)


    def __repr__(self) -> str:
        if self.is_reference and self._reference is not None:
            return type(self).__name__ + '.refer("' + self.identifier + '")'
        return super().__repr__()


    def __hash__(self):
        # We need to explicitely set it here again, because defining __eq__ sets __hash__ to None
        return super().__hash__()


    # ======// Serialization //===================================================================//


    @property
    def inscribed_toplevel_nodes(self) -> set[DatapackNode]:
        nodes = set()
        if not all(v is None for f, v in self.fields.items() if f != "_reference"):
            nodes.add(self)
            for param, value in self.fields.items():
                if isinstance(value, DatapackNode):
                    nodes |= value.inscribed_toplevel_nodes
        return nodes


    @property
    def identifier(self) -> str:
        if self._reference is not None:
            return (
                self._reference
                if ":" in self._reference
                else "minecraft:" + self._reference
            )
        from rhombus import engine
        return engine.generate_identifier(self.serialize_toplevel())


    def serialize_toplevel(self) -> JSONDict:
        return {
            parameter: serialize_any_inline(value)
            for parameter, value in self.fields.items()
            if value is not None
        }


    def serialize_inline(self) -> str:
        return self.identifier


    @classmethod
    def deserialize_toplevel(cls, data: JSONDict) -> Self:
        fields = annotated_fields(cls)

        return cls(
            **{
                parameter: deserialize_any_inline(value, tp)
                for parameter, value in data.items()
                if parameter in fields
                for tp in (fields[parameter],)
            }
        )


    @classmethod
    def deserialize_inline(cls, data: str) -> Self:
        id = "minecraft:" + data if ":" not in data else data
        dp = rho.datapack
        if dp is not None and (file := dp[cls.fileclass].get(id)) is not None:
            return cls.deserialize_toplevel(file.data)
        return cls.refer(id)


    # ======// Workflow //========================================================================//


    @classmethod
    def refer(cls, identifier: str, /) -> Self:
        "Creates an instance of this datapack resource class that references an externally provided resource."
        identifier = "minecraft:" + identifier if ":" not in identifier else identifier
        instance = cls(**{param: None for param in annotated_fields(cls)})
        object.__setattr__(instance, "_reference", identifier)
        return instance


    def named(self, identifier: str) -> Self:
        """Creates a new datapack resource object with a specific identifier."""
        if not isinstance(identifier, str):
            raise TypeError("Can only assign string identifiers")
        identifier = "minecraft:" + identifier if ":" not in identifier else identifier
        instance = copy.deepcopy(self)
        object.__setattr__(instance, "_reference", identifier)
        return instance