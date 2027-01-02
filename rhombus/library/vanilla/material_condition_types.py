from typing import ClassVar, Literal

from beet.contrib.worldgen import WorldgenMaterialCondition

from rhombus.core.data import TypedDatapackNode, field
from rhombus.core.utils import BeetFile
from rhombus.library.vanilla.common import VerticalAnchor
from rhombus.library.vanilla.density_function_types import NoiseDefinition


# TODO: Ensure that conditions get always inlined in old versions and "deny" partitions/namings

# TODO: Move to core for symmetry? Or DensityFunction to library? Latter could be difficult
class MaterialCondition(TypedDatapackNode, versions=(8, ...)):
    fileclass: ClassVar[BeetFile] = WorldgenMaterialCondition


class above_preliminary_surface(MaterialCondition):
    id: ClassVar[str] = "minecraft:above_preliminary_surface"


class biome(MaterialCondition):
    id: ClassVar[str] = "minecraft:biome"
    biome_is: list[str]


class hole(MaterialCondition):
    id: ClassVar[str] = "minecraft:hole"


class noise_threshold(MaterialCondition):
    id: ClassVar[str] = "minecraft:noise_threshold"
    noise: NoiseDefinition
    min_threshold: float
    max_threshold: float
    is_3d: bool = field(added_with=105)


class Not(MaterialCondition):
    id: ClassVar[str] = "minecraft:not"
    invert: MaterialCondition


class steep(MaterialCondition):
    id: ClassVar[str] = "minecraft:steep"
    
    
class stone_depth(MaterialCondition):
    id: ClassVar[str] = "minecraft:stone_depth"
    surface_style: Literal["floor", "ceiling"]
    offset: int
    add_surface_depth: bool
    secondary_depth_range: int
    
    
class temperature(MaterialCondition):
    id: ClassVar[str] = "minecraft:temperature"
    
    
class vertical_gradient(MaterialCondition):
    id: ClassVar[str] = "minecraft:vertical_gradient"
    random_name: str
    true_at_and_below: VerticalAnchor
    false_at_and_above: VerticalAnchor
    
    
class water(MaterialCondition):
    id: ClassVar[str] = "minecraft:water"
    offset: int
    surface_depth_multiplier: int = field(validate=lambda x: -20 <= x <= 20)
    add_stone_depth: bool
    
    
class y_above(MaterialCondition):
    id: ClassVar[str] = "minecraft:y_above"
    anchor: VerticalAnchor
    surface_depth_multiplier: int = field(validate=lambda x: -20 <= x <= 20)
    add_stone_depth: bool