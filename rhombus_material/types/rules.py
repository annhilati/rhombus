from typing import ClassVar, Optional

from rhombus.core.data import DatapackNode, DensityFunction, field, serialize_any_inline
from rhombus.core.utils import JSONDict

from rhombus_material.types.conditions import MaterialCondition

from rhombus.library.vanilla.common import BlockState


# NOTE: Some fields changed and conditions got added during the snapshots of datapack version 8. They are not present.
# NOTE: The noise_gradient material condition is also not present since it only existed for 5 snapshots.

class MaterialRule(DatapackNode, versions=(8, ...)):
    type: ClassVar[str] # id or type? 

    def serialize_toplevel(self):
        return {
            "type": self.type,
            **{k: serialize_any_inline(v) for k, v in self.fields.items()}
        }


    # TODO: Deserialization. We need a general solution for this now? I think it should be a classvar register


class Reference(MaterialRule):
    target: str
    definition: MaterialRule | None = None

    def serialize_inline(self) -> str:
        return self.target


class badlands(MaterialRule):
    type: ClassVar[str] = "minecraft:badlands"
    
    
class block(MaterialRule):
    type: ClassVar[str] = "minecraft:block"
    result_state: BlockState
    
    
class ore_vein(MaterialRule, versions=(118, ...)):
    type: ClassVar[str] = "minecraft:ore_vein"
    ore_block: BlockState
    raw_ore_block: BlockState
    filler_block: BlockState
    raw_ore_chance: float = field(validate=lambda x: 0 <= x <= 1)
    density: DensityFunction
    richness: DensityFunction
    filler_gap: DensityFunction
    
    
class condition(MaterialRule):
    type: ClassVar[str] = "minecraft:condition"
    if_true: MaterialCondition
    then_run: MaterialRule
    
    
class sequence(MaterialRule):
    type: ClassVar[str] = "minecraft:sequence"
    sequence: list[MaterialRule]

