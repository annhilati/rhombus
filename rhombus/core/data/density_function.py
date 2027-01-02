__all__ = [
    "DensityFunction",
    "SimpleDensityFunction",
    "MappedDensityFunction",
    "DoubleArgumentDensityFunction",
    "Reference",
    "constant",
    "Unknown",
]

from typing import ClassVar, Self
import warnings

from beet.contrib.worldgen import WorldgenDensityFunction

from rhombus.core.data.node import TypedDatapackNode, field
from rhombus.core.utils import JSONDict, JSONValue, BeetFile


# ======// DensityFunction Base Class //==========================================================//

class DensityFunction(TypedDatapackNode):
    """The **`DensityFunction`** base class implements functionality for nodes
    in the abstract syntax tree of Rhombus that also resemble operations in the
    abstract syntax tree of a density function (so called density function types).
    """

    fileclass: ClassVar[type[BeetFile]] = WorldgenDensityFunction

    # ======// Serialization //===================================================================//

    @classmethod
    def _on_unknown_type(cls, type_id: str, data: JSONDict) -> Self:
        warnings.warn(
            f"Could not deserialize density function with type '{type_id}' from dictionary "
            "because no DensityFunction class with that id is defined. "
            "A 'Unknown' type instance was created instead, containing the raw data."
        )
        return Unknown.deserialize_toplevel(data)

    @classmethod
    def deserialize_toplevel(cls, data: JSONDict | float | int | str) -> Self:
        if cls is DensityFunction:
            if isinstance(data, dict):
                return super().deserialize_toplevel(data)
            elif isinstance(data, (int, float)):
                return constant(float(data))
            elif isinstance(data, str):
                warnings.warn(f"Deserializing a density function reference at top-level: {data!r}")
                return Reference.deserialize_inline(data)
            else:
                raise TypeError(
                    f"Cannot deserialize density function from type '{type(data).__name__}' at top level"
                )

        return super().deserialize_toplevel(data)

    @classmethod
    def deserialize_inline(cls, data: JSONDict | float | int | str) -> Self:
        # Literal reference
        if isinstance(data, str):
            return Reference.deserialize_inline(data)
        # Constant or dictionary
        elif isinstance(data, (dict, float, int)):
            return cls.deserialize_toplevel(data)
        else:
            raise TypeError(
                f"Cannot deserialize inline density function from type '{type(data).__name__}'"
            )


# ======// Utility Base Classes //================================================================//


class SimpleDensityFunction(DensityFunction):
    """The **`SimpleDensityFunction`** base class implements functionality for
    density function types with no arguments.
    """


class MappedDensityFunction(DensityFunction):
    """The **`MappedDensityFunction`** base class implements functionality for
    density function types that map an argument `input` to a value.
    """

    input: DensityFunction = field(legacy_keys={111.0: "argument"})

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.input.__repr__()})"
        

class DoubleArgumentDensityFunction(DensityFunction):
    """The **`DoubleArgumentDensityFunction`** base class implements functionality for
    density function types that take two arguments `left` and `right`.
    """

    left: DensityFunction = field(legacy_keys={111.0: "argument1"})
    right: DensityFunction = field(legacy_keys={111.0: "argument2"})

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.left.__repr__()}, {self.right.__repr__()})" 


# ======// Primitives //==========================================================================//


Reference = DensityFunction.Reference


def _serialize_unresolved_density_reference(self: DensityFunction) -> JSONDict:
    import rhombus.library.vanilla.density_function_types as dft
    return dft.add(self, constant(0.0)).serialize_toplevel()


Reference._serialize_unresolved = _serialize_unresolved_density_reference  # type: ignore[attr-defined]


class constant(DensityFunction):
    id: ClassVar[str] = "minecraft:constant"
    value: float = field(legacy_keys={111: "argument"})
        # values are technically restricted, but we split them on serialization so no need to validate them here

    @classmethod
    def deserialize_toplevel(cls, data: dict | int | float):
        if isinstance(data, dict):
            return super().deserialize_toplevel(data)
        return cls(float(data))

    def serialize_toplevel(self) -> float | JSONDict:
        import rhombus.library.vanilla.density_function_types as dft 

        def ensure_not_exceeding_limit(value: float) -> JSONValue:
            if abs(value) <= dft.literal_number_limit:
                return value

            return dft.mul(
                ensure_not_exceeding_limit(value / dft.literal_number_limit),
                dft.literal_number_limit,
            ).serialize_inline()

        return ensure_not_exceeding_limit(self.value)

    def __repr__(self) -> str:
        return str(self.value)


Unknown = DensityFunction.Unknown
