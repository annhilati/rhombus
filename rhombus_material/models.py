from typing import ClassVar, Literal, Optional

from rhombus.core.models import DatapackNode, DensityFunction, CodecStruct, field, serialize_any_inline
from rhombus.core.utils import JSONDict
from rhombus.library.vanilla.types import NoiseDefinition, VerticalAnchor


class BlockState(CodecStruct):

    def __post_init__(self):
        self.id = "minecraft:" + self.id if ":" not in self.id else self.id

    id: str
    properties: Optional[JSONDict] = None


# NOTE: Some fields changed and conditions got added during the snapshots of datapack version 8. They are not present.
# NOTE: The noise_gradient material condition is also not present since it only existed for 5 snapshots.

class MaterialRule(DatapackNode, versions=(8, ...)):
    type: ClassVar[str] # id or type? 

    def serialize_toplevel(self):
        return {
            "type": self.type,
            **{k: serialize_any_inline(v) for k, v in self.fields.items()}
        }


    # TODO: Deserialization       
  
    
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
    
    
# ======// Conditions //=========================================================================//
    
    
class MaterialCondition(DatapackNode, versions=(8, ...)):
    type: ClassVar[str]

    def serialize_toplevel(self):
        return {
            "type": self.type,
            **{k: serialize_any_inline(v) for k, v in self.fields.items()}
        }
    
    
class above_preliminary_surface(MaterialCondition):
    type: ClassVar[str] = "minecraft:above_preliminary_surface"
    
    
class biome(MaterialCondition):
    type: ClassVar[str] = "minecraft:biome"
    biome_is: list[str]
    
    
class hole(MaterialCondition):
    type: ClassVar[str] = "minecraft:hole"
    
    
class noise_threshold(MaterialCondition):
    type: ClassVar[str] = "minecraft:noise_threshold"
    noise: NoiseDefinition
    min_threshold: float
    max_threshold: float
    is_3d: bool = field(added_with=105)

    
class Not(MaterialCondition):
    type: ClassVar[str] = "minecraft:not"
    invert: MaterialCondition
    
    
class steep(MaterialCondition):
    type: ClassVar[str] = "minecraft:steep"
    
    
class stone_depth(MaterialCondition):
    type: ClassVar[str] = "minecraft:stone_depth"
    surface_style: Literal["floor", "ceiling"]
    offset: int
    add_surface_depth: bool
    secondary_depth_range: int
    
    
class temperature(MaterialCondition):
    type: ClassVar[str] = "minecraft:temperature"
    
    
class vertical_gradient(MaterialCondition):
    type: ClassVar[str] = "minecraft:vertical_gradient"
    random_name: str
    true_at_and_below: VerticalAnchor
    false_at_and_above: VerticalAnchor
    
    
class water(MaterialCondition):
    type: ClassVar[str] = "minecraft:water"
    offset: int
    surface_depth_multiplier: int = field(validate=lambda x: -20 <= x <= 20)
    add_stone_depth: bool
    
    
class y_above(MaterialCondition):
    type: ClassVar[str] = "minecraft:y_above"
    anchor: VerticalAnchor
    surface_depth_multiplier: int = field(validate=lambda x: -20 <= x <= 20)
    add_stone_depth: bool