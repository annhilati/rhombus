from typing import Iterable, Literal
import uuid

from rhombus.core.utils import JSONDict
from rhombus.library.vanilla.common import BlockState, VerticalAnchor # re-export
from rhombus.library.vanilla import material_condition_types as mct
from rhombus.std.noise import Noise
from rhombus.std.builtin.density import Density

from rhombus.library.vanilla import material_rule_types as mrt
from rhombus.material.builtin.material import Material
from rhombus.material.builtin.condition import Condition, SimpleCondition
from rhombus.material.dec import macro


# ======// Placers //============================================================================//


# TODO: Do we even need a decorator here? We lowkey can also resolve manually. But check regarding laziness
@macro
def block(id: str, properties: JSONDict = {}):
    id = "minecraft:" + id if not ":" in id else id
    return Material(mrt.block(BlockState(id, properties or None)))


@macro
def badlands():
    return Material(mrt.badlands())


@macro
def ore_vein(
    ore_block: str | BlockState,
    raw_ore_block: str | BlockState,
    filler_block: str | BlockState,
    raw_ore_chance: float,
    density: Density,
    richness: Density,
    filler_gap: Density,
):
    return Material(mrt.ore_vein(
        ore_block=ore_block if isinstance(ore_block, BlockState) else BlockState(ore_block),
        raw_ore_block=raw_ore_block if isinstance(raw_ore_block, BlockState) else BlockState(raw_ore_block),
        filler_block=filler_block if isinstance(filler_block, BlockState) else BlockState(filler_block),
        raw_ore_chance=raw_ore_chance,
        density=density.build(),
        richness=richness.build(),
        filler_gap=filler_gap.build()
    ))


# ======// Conditions //=========================================================================//


def vertical_gradient(true_at_and_below: VerticalAnchor, false_at_and_above: VerticalAnchor, key: str = ...) -> Condition:
    key = key if key is not ... else str(uuid.uuid4()).replace("-", "")
    return SimpleCondition(mct.vertical_gradient(
        true_at_and_below=true_at_and_below,
        false_at_and_above=false_at_and_above,
        random_name=key
    ))


def above_preliminary_surface() -> Condition:
    return SimpleCondition(mct.above_preliminary_surface())


def biome(biome: str | Iterable[str]) -> Condition:
    biomes = [biome if ":" in biome else "minecraft:" + biome] if isinstance(biome, str) else [b if ":" in b else "minecraft:" + b for b in set(biome)]
    return SimpleCondition(mct.biome(biomes))


def hole() -> Condition:
    return SimpleCondition(mct.hole())


def noise_threshold(noise: Noise, min: float, max: float, is_3d: bool) -> Condition:
    if min > max:
        min, max = max, min
    return SimpleCondition(mct.noise_threshold(noise=noise.build(), max_threshold=max, min_threshold=min, is_3d=is_3d))


def steep() -> Condition:
    return SimpleCondition(mct.steep())


def stone_depth(surface_style: Literal["floor", "ceiling"], offset: int, add_surface_depth: bool, secondary_depth_range: int) -> Condition:
    return SimpleCondition(mct.stone_depth(surface_style=surface_style, offset=offset, add_surface_depth=add_surface_depth, secondary_depth_range=secondary_depth_range))


def it_rains() -> Condition:
    return SimpleCondition(mct.temperature())


def water(offset: int, surface_depth_multiplier: int, add_stone_depth: bool) -> Condition:
    return SimpleCondition(mct.water(offset=offset, surface_depth_multiplier=surface_depth_multiplier, add_stone_depth=add_stone_depth))


def y_above(anchor: VerticalAnchor, surface_depth_multiplier: int, add_stone_depth: bool) -> Condition:
    return SimpleCondition(mct.y_above(anchor=anchor, surface_depth_multiplier=surface_depth_multiplier, add_stone_depth=add_stone_depth))