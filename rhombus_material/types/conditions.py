from typing import ClassVar, Literal

from rhombus.core.data import DatapackNode, field, serialize_any_inline
from rhombus.library.vanilla.common import VerticalAnchor
from rhombus.library.vanilla.density_function_types import NoiseDefinition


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