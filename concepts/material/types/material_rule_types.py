from typing import ClassVar, Optional, Self

from rhombus.core.data import CodecStruct, DensityFunction, TypedDatapackNode, field
from rhombus.core.utils import JSONDict, JSONValue

from concepts.material.types.material_condition_types import MaterialCondition


class BlockState(CodecStruct):

    def __post_init__(self):
        self.id = "minecraft:" + self.id if ":" not in self.id else self.id

    id: str = field(legacy_keys={115: "Name"})
    properties: Optional[JSONDict] = field(None, legacy_keys={115: "Properties"})


# NOTE: Some fields changed and conditions got added during the snapshots of datapack version 8. They are not present.
# NOTE: The noise_gradient material condition is also not present since it only existed for 5 snapshots.

class MaterialRule(TypedDatapackNode, versions=(8, ...)):
    
    @classmethod
    def deserialize_toplevel(cls, data: JSONDict | str) -> Self:
        if cls is MaterialRule and isinstance(data, str):
            return Reference.deserialize_inline(data)
        return super(MaterialRule, cls).deserialize_toplevel(data)

    @classmethod
    def deserialize_inline(cls, data: JSONValue) -> Self:
        if isinstance(data, str):
            return Reference.deserialize_inline(data)
        return cls.deserialize_toplevel(data)


class badlands(MaterialRule):
    id: ClassVar[str] = "minecraft:badlands"


class block(MaterialRule):
    id: ClassVar[str] = "minecraft:block"
    result_state: BlockState


class ore_vein(MaterialRule, versions=(118, ...)):
    id: ClassVar[str] = "minecraft:ore_vein"
    ore_block: BlockState
    raw_ore_block: BlockState
    filler_block: BlockState
    raw_ore_chance: float = field(validate=lambda x: 0 <= x <= 1)
    density: DensityFunction
    richness: DensityFunction
    filler_gap: DensityFunction


class condition(MaterialRule):
    id: ClassVar[str] = "minecraft:condition"
    if_true: MaterialCondition
    then_run: MaterialRule


class sequence(MaterialRule):
    id: ClassVar[str] = "minecraft:sequence"
    sequence: list[MaterialRule]


# TODO: Some common abstraction for references would be awesome
class Reference(MaterialRule):
    target: str
    definition: MaterialRule | None = None

    def serialize_inline(self) -> str:
        return self.target

    @classmethod
    def deserialize_inline(cls, data: JSONValue) -> Self:
        if isinstance(data, str):
            target = "minecraft:" + data if ":" not in data else data
            return cls(target=target)
        raise TypeError(f"Cannot deserialize Reference from type '{type(data).__name__}'")
