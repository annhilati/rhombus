from typing import ClassVar, Literal, Optional

from beet.contrib.worldgen import WorldgenNoise

from rhombus.core.data import (
    DensityFunction,
    SimpleDensityFunction,
    MappedDensityFunction,
    DoubleArgumentDensityFunction,
    Reference,
    constant,
    DatapackResource,
    CodecStruct,
    field,
)
from rhombus.core.utils import BeetFile
from rhombus import runtime

from rhombus.library.vanilla.common import VerticalAnchor

literal_number_limit: float = 1000000.0
"""The maximum literal value allowed as a density function shorthand and
in the value field of the `minecraft:constant` density function type.
"""
# This corresponds to net.minecraft.world.level.levelgen.DensityFunctions.NOISE_VALUE_CODEC



_ = Reference, constant


class RoundingDensityFunction(MappedDensityFunction):
    multiple: DensityFunction
 

# ======// Model Classes //======================================================================//


class abs(MappedDensityFunction):
    id: ClassVar[str] = "minecraft:abs"


class add(DoubleArgumentDensityFunction):
    id: ClassVar[str] = "minecraft:add"


class beardifier(SimpleDensityFunction):
    id: ClassVar[str] = "minecraft:beardifier"


class blend_alpha(SimpleDensityFunction):
    id: ClassVar[str] = "minecraft:blend_alpha"


class blend_density(MappedDensityFunction):
    id: ClassVar[str] = "minecraft:blend_density"


class blend_offset(SimpleDensityFunction):
    id: ClassVar[str] = "minecraft:blend_offset"


class cache(MappedDensityFunction):
    id: ClassVar[str] = field("minecraft:cache", legacy_values={118: "minecraft:cache_once"})


class ceil(RoundingDensityFunction, versions=(111, ...)):
    id: ClassVar[str] = "minecraft:ceil"


class clamp(DensityFunction):
    id: ClassVar[str] = "minecraft:clamp"
    input: DensityFunction = field(validate=lambda x: not isinstance(x, Reference) if runtime.rho.datapack_version < 101.2 else True)
    min: float
    max: float


class cube(MappedDensityFunction):
    id: ClassVar[str] = "minecraft:cube"
    

class distance_to_point(DensityFunction, versions=(113, ...)):
    id: ClassVar[str] = "minecraft:distance_to_point"
    point: tuple[int, int, int]
    metric: Literal["euclidean", "euclidean_squared", "manhattan", "chebyshev"]


class div(DoubleArgumentDensityFunction, versions=(111, ...)):
    id: ClassVar[str] = "minecraft:div"


class domain_warp(DensityFunction, versions=(125.1, ...)):
    id: ClassVar[str] = "minecraft:domain_warp"
    input: DensityFunction
    offset_x: DensityFunction | None = field(None, validate=lambda x, df: any(o is not None for o in (df.offset_x, df.offset_y, df.offset_z)))
    offset_y: DensityFunction | None = None
    offset_z: DensityFunction | None = None


class end_outer_islands(SimpleDensityFunction, versions=(113, ...)):
    id: ClassVar[str] = "minecraft:end_outer_islands"


class find_top_surface(DensityFunction, versions=(82, ...)):
    id: ClassVar[str] = "minecraft:find_top_surface"
    density: DensityFunction
    upper_bound: DensityFunction
    lower_bound: int
    cell_height: int


class floor(RoundingDensityFunction, versions=(111, ...)):
    id: ClassVar[str] = "minecraft:floor"


class gradient(DensityFunction, versions=(113, ...)):
    id: ClassVar[str] = "minecraft:gradient"
    axis: Literal["x", "y", "z"]
    tiling: Literal["clamp_to_edge", "repeat", "mirrored_repeat"]
    from_coordinate: int | VerticalAnchor = field(legacy_types={125.1: int}, validate=lambda x, df: False if isinstance(x, VerticalAnchor) and df.axis != "y" else True)
    to_coordinate: int | VerticalAnchor = field(legacy_types={125.1: int}, validate=lambda x, df: False if (isinstance(x, VerticalAnchor) and df.axis != "y") or x == df.from_coordinate else True)
    from_value: float = field(validate=lambda x: -literal_number_limit <= x <= literal_number_limit)
    to_value: float = field(validate=lambda x: -literal_number_limit <= x <= literal_number_limit)


class half_negative(MappedDensityFunction):
    id: ClassVar[str] = "minecraft:half_negative"


class interval_select(DensityFunction, versions=(104, ...)):
    id: ClassVar[str] = "minecraft:interval_select"
    input: DensityFunction
    thresholds: list[float] = field(validate=lambda x: len(x) > 0)
    functions: list[DensityFunction] = field(validate=lambda x, df: len(x) == len(df.thresholds) + 1)


class lerp(DensityFunction, versions=(111, ...)):
    id: ClassVar[str] = "minecraft:lerp"
    alpha: DensityFunction
    first: DensityFunction
    second: DensityFunction


class log(MappedDensityFunction, versions=(113, ...)):
    id: ClassVar[str] = "minecraft:log"


class max(DoubleArgumentDensityFunction):
    id: ClassVar[str] = "minecraft:max"


class min(DoubleArgumentDensityFunction):
    id: ClassVar[str] = "minecraft:min"


class mul(DoubleArgumentDensityFunction):
    id: ClassVar[str] = "minecraft:mul"


class negate(MappedDensityFunction, versions=(111, ...)):
    id: ClassVar[str] = "minecraft:negate"
    

class NoiseDefinition(DatapackResource):
    fileclass: ClassVar[type[BeetFile]] = WorldgenNoise
    
    base_octave: int = field(legacy_keys={113: "firstOctave"}, validate=lambda x: True if runtime.rho.datapack_version < 113 or -32 <= x <= 32 else False) # If legacy_random_source in the noise settings is true, it must be an integer between -32 and 0 (inclusive).
    amplitude_modifiers: Optional[list[float]] = field(legacy_keys={113: "amplitudes"}, legacy_types={113: list[float]})
    base_amplitude: float = field(1.0, added_with=113)
    octave_count: int = field(1, added_with=113) # If legacy_random_source in the noise settings is true, octave_count + base_octave needs to be less than or equal to 1.
    normalize: bool | Literal["legacy"] = field(True, added_with=113)

class noise(DensityFunction):
    id: ClassVar[str] = "minecraft:noise"
    noise: NoiseDefinition
    xz_scale: float
    y_scale: float
    shift_x: DensityFunction = field(constant(0), added_with=118)
    shift_y: DensityFunction = field(constant(0), added_with=118)
    shift_z: DensityFunction = field(constant(0), added_with=118)


class old_blended_noise(DensityFunction, versions=(9, ...)):
    id: ClassVar[str] = "minecraft:old_blended_noise"
    xz_scale: float = field(added_with=10, validate=lambda x: 0.001 <= x <= 1000)
    y_scale: float = field(added_with=10, validate=lambda x: 0.001 <= x <= 1000)
    xz_factor: float = field(added_with=10, validate=lambda x: 0.001 <= x <= 1000)
    y_factor: float = field(added_with=10, validate=lambda x: 0.001 <= x <= 1000)
    smear_scale_multiplier: float = field(added_with=10, validate=lambda x: 1 <= x <= 8)


class pow(DensityFunction, versions=(113, ...)):
    id: ClassVar[str] = "minecraft:pow"
    base: DensityFunction
    exponent: DensityFunction
    

class quarter_negative(MappedDensityFunction):
    id: ClassVar[str] = "minecraft:quarter_negative"


class range_choice(DensityFunction):
    id: ClassVar[str] = "minecraft:range_choice"
    input: DensityFunction
    min_inclusive: float
    max_exclusive: float
    when_in_range: DensityFunction
    when_out_of_range: DensityFunction


class reciprocal(MappedDensityFunction, versions=(82, ...)):
    id: ClassVar[str] = field("minecraft:reciprocal", legacy_values={111.0: "minecraft:invert"})


class round(RoundingDensityFunction, versions=(111, ...)):
    id: ClassVar[str] = "minecraft:round"


class shift(DensityFunction):
    id: ClassVar[str] = "minecraft:shift"
    noise: NoiseDefinition = field(legacy_keys={111.0: "argument"})


class shift_a(DensityFunction):
    id: ClassVar[str] = "minecraft:shift_a"
    noise: NoiseDefinition = field(legacy_keys={111.0: "argument"})


class shift_b(DensityFunction):
    id: ClassVar[str] = "minecraft:shift_b"
    noise: NoiseDefinition = field(legacy_keys={111.0: "argument"})


class sign(MappedDensityFunction, versions=(113, ...)):
    id: ClassVar[str] = "minecraft:sign"


class slice(DensityFunction, versions=(113, ...)):
    id: ClassVar[str] = "minecraft:slice"
    input: DensityFunction
    axis: Literal["x", "y", "z"]
    coordinate: int


class SplinePoint(CodecStruct):
    location: float
    value: "DensityFunction | SplineConfig"
    derivative: float

class SplineConfig(CodecStruct):
    coordinate: DensityFunction
    points: list[SplinePoint]

class spline(DensityFunction):
    id: ClassVar[str] = "minecraft:spline"
    spline: SplineConfig
    min_value: float = field(0, removed_with=10.0)
    max_value: float = field(0, removed_with=10.0)


class square(MappedDensityFunction):
    id: ClassVar[str] = "minecraft:square"
    

class sqrt(MappedDensityFunction, versions=(113, ...)):
    id: ClassVar[str] = "minecraft:sqrt"


class squeeze(MappedDensityFunction):
    id: ClassVar[str] = "minecraft:squeeze"


class sub(DoubleArgumentDensityFunction, versions=(111, ...)):
    id: ClassVar[str] = "minecraft:sub"
    

class truncate(RoundingDensityFunction, versions=(111, ...)):
    id: ClassVar[str] = "minecraft:truncate"


class AxisScaling(CodecStruct, versions=(125, ...)):
    mode: Literal["nearest_neighbor", "interpolate_linear", "interpolate_cosine", "interpolate_cubic", "b_spline_cubic"]
    cell_size: int = field(validate=lambda x: 1 <= x <= 64)

class upscale(DensityFunction, versions=(125, ...)):
    id: ClassVar[str] = "minecraft:upscale"
    input: DensityFunction
    x: AxisScaling
    y: AxisScaling
    z: AxisScaling
    
  
# ======// Legacy Density Function Types //======================================================//
    
    
class cache_2d(MappedDensityFunction, versions=(9, 118)):
    id: ClassVar[str] = "minecraft:cache_2d"


class cache_all_in_cell(MappedDensityFunction, versions=(9, 118)):
    id: ClassVar[str] = "minecraft:cache_all_in_cell"


class end_islands(SimpleDensityFunction, versions=(9, 113)):
    id: ClassVar[str] = "minecraft:end_islands"


class flat_cache(MappedDensityFunction, versions=(9, 118)):
    id: ClassVar[str] = "minecraft:flat_cache"
    
    
class interpolated(MappedDensityFunction, versions=(9, 125)):
    id: ClassVar[str] = "minecraft:interpolated"
    cell_size_xz: int = field(added_with=118, validate=lambda x: x > 0)
    cell_size_y: int = field(added_with=118, validate=lambda x: x > 0)


class shifted_noise(DensityFunction, versions=(9, 118)):
    id: ClassVar[str] = "minecraft:shifted_noise"
    noise: NoiseDefinition
    xz_scale: float
    y_scale: float
    shift_x: DensityFunction
    shift_y: DensityFunction
    shift_z: DensityFunction
    

class slide(MappedDensityFunction, versions=(9, 10)):
    id: ClassVar[str] = "minecraft:slide"


class terrain_shaper_spline(DensityFunction, versions=(9, 10)):
    id: ClassVar[str] = "minecraft:terrain_shaper_spline"
    spline: Literal["offset", "factor", "jaggedness"]
    min_value: float
    max_value: float
    continentalness: DensityFunction
    erosion: DensityFunction
    weirdness: DensityFunction


class weird_scaled_sampler(DensityFunction, versions=(9, 104)):
    id: ClassVar[str] = "minecraft:weird_scaled_sampler"
    input: DensityFunction
    noise: NoiseDefinition
    rarity_value_mapper: Literal["type_1", "type_2"]


class y_clamped_gradient(DensityFunction, versions=(9, 113)):
    id: ClassVar[str] = "minecraft:y_clamped_gradient"
    from_y: int = field(validate=lambda x: -4064 <= x <= 4062)
    to_y: int = field(validate=lambda x: -4064 <= x <= 4062)
    from_value: float
    to_value: float
