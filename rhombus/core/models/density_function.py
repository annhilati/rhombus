__all__ = [
    "DensityFunction",
    "SimpleDensityFunction",
    "MappedDensityFunction",
    "DoubleArgumentDensityFunction",
    "Reference",
    "constant",
    "Unknown",
]

from contextlib import contextmanager
from contextvars import ContextVar
from graphlib import CycleError
from typing import ClassVar, Self
import warnings

from beet.contrib.worldgen import WorldgenDensityFunction

from rhombus.core.node import (
    DatapackNode,
    field,
)
from rhombus.core.utils import JSONDict, JSONValue, BeetFile
from rhombus import runtime


class _ReferenceReader:
    """Share resolved nodes only for the duration of a single datapack read."""

    def __init__(self):
        self.pack = runtime.rho.datapack
        self.inline = runtime.rho.deserialize_references_inline
        self.versions = runtime.rho.versions.copy()
        self.resolved: dict[str, DensityFunction] = {}
        self.active: dict[str, None] = {}

    def resolve(self, target: str) -> DensityFunction:
        if target in self.resolved:
            return self.resolved[target]
        if target in self.active:
            path = list(self.active)
            cycle = path[path.index(target):] + [target]
            raise CycleError("Circular density reference: " + " -> ".join(cycle), cycle)

        file = self.pack[WorldgenDensityFunction].get(target)
        if file is None:
            return Reference(target)

        self.active[target] = None
        try:
            definition = DensityFunction.deserialize_toplevel(file.data)
            result = definition if self.inline else Reference(target, definition)
            self.resolved[target] = result
            return result
        finally:
            del self.active[target]


_reader: ContextVar[_ReferenceReader | None] = ContextVar("density_reader", default=None)


@contextmanager
def _reference_scope():
    reader = _reader.get()
    if (
        reader is not None
        and reader.pack is runtime.rho.datapack
        and reader.inline == runtime.rho.deserialize_references_inline
        and reader.versions == runtime.rho.versions
    ):
        yield reader
    else:
        reader = _ReferenceReader()
        with _reader.set(reader):
            try:
                yield reader
            finally:
                # Contexts copied by extensions can outlive the read.
                reader.pack = None
                reader.resolved.clear()


# ======// DensityFunction Base Class //==========================================================//

class DensityFunction(DatapackNode):
    """The **`DensityFunction`** base class implements functionality for nodes
    in the abstract syntax tree of Rhombus that also resemble operations in the
    abstract syntax tree of a density function (so called density function types).
    """

    fileclass: ClassVar[type[BeetFile]] = WorldgenDensityFunction
    id: ClassVar[str]

    # ======// Serialization //===================================================================//

    def serialize_toplevel(self) -> JSONDict:
        type_id = self.id
        if (legacy_values := self.__class__.__rhombus_legacy_values__.get("id")):
            ns = self.__class__.__rhombus_namespace__
            for threshold, val in sorted(legacy_values.items(), reverse=False):
                if runtime.rho._check_version(threshold, namespace=ns) is False:
                    type_id = val
                    break

        return {"type": type_id} | super().serialize_toplevel()

    # serialize_inline() is inherited from DatapackNode

    @classmethod
    def deserialize_toplevel(cls, data: JSONDict | float | int) -> Self:

        if cls is DensityFunction:
            # Standard JSON object with 'type' key
            if isinstance(data, dict):
                type_field: str | None = data.get("type")

                if type_field is None:
                    raise ValueError(
                        "Cannot deserialize density function from dictionary without key 'type'"
                    )
                if ":" not in type_field:
                    type_field = "minecraft:" + type_field

                target_class = runtime.rho.density_function_type_deserialization_register.get(
                    type_field
                )
                if target_class is None:
                    warnings.warn(
                        f"Could not deserialize density function with type '{type_field}' from dictionary "
                        "because no DensityFunction class with that id is defined. "
                        "A 'Unknown' type instance was created instead, containing the raw data."
                    )
                    return Unknown.deserialize_toplevel(data)

                if runtime.rho.datapack is None:
                    return target_class.deserialize_toplevel(data)
                with _reference_scope():
                    return target_class.deserialize_toplevel(data)

            # Literal constant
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


class Reference(DensityFunction):
    target: str
    definition: "DensityFunction | None" = None

    def __post_init__(self):
        if not isinstance(self.target, str) or not self.target:
            raise ValueError("Reference must have a target of type str defined")
        if self.definition is not None and not isinstance(
            self.definition, DensityFunction
        ):
            raise ValueError(
                f"Cannot initialize Reference object with default of type {type(self.definition).__name__}"
            )

    @property
    def identifier(self) -> str:
        return self.target

    @classmethod
    def deserialize_inline(cls, data: str) -> Self | DensityFunction:
        data = "minecraft:" + data if ":" not in data else data

        if runtime.rho.datapack is None:
            return Reference(data)
        with _reference_scope() as reader:
            return reader.resolve(data)

    # deserialize_toplevel() is not a realistic scenario

    def serialize_toplevel(self) -> JSONDict:
        if self.definition is not None:
            return self.definition.serialize_toplevel()

        import rhombus.library.vanilla.types as vt
        return vt.add(self, constant(0.0)).serialize_toplevel()

    def serialize_inline(self) -> str:
        return self.target

    @property
    def inscribed_toplevel_nodes(self) -> set[DatapackNode]:
        nodes = set()
        if self.definition is not None:
            nodes.add(self)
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
        import rhombus.library.vanilla.types as vt 

        def ensure_not_exceeding_limit(value: float) -> JSONValue:
            if abs(value) <= vt.literal_number_limit:
                return value

            return vt.mul(
                ensure_not_exceeding_limit(value / vt.literal_number_limit),
                vt.literal_number_limit,
            ).serialize_inline()

        return ensure_not_exceeding_limit(self.value)

    def __repr__(self) -> str:
        return str(self.value)


class Unknown(DensityFunction):
    id: str
    data: JSONDict

    @classmethod
    def deserialize_toplevel(cls, data: JSONDict) -> Self:
        return cls(data["type"], {k: v for k, v in data.items() if k != "type"})

    def serialize_toplevel(self) -> JSONDict:
        return self.data | {"type": self.id}
