"""Macros for working with noises."""

__all__ = [
    "Noise",
    "noise",
    "random",
    "blended_noise",
    "shift",
    "shift_a",
    "shift_b",
    "end_outer_islands",
    "end_islands",
    "weird_scaled_sampler",
    "cellular_noise"
]

from typing import Literal, ClassVar
import itertools
import math as pymath
import uuid

from rhombus.library.vanilla import density_function_types as dft
from rhombus.std.builtin.density import Density, AnyDensity
from rhombus.std.builtin.macros import macro, implementation
from rhombus.std.builtin.rhombus_object import DatapackResourceConfig
from rhombus.std import caching, math, conditional
from rhombus import engine, runtime


class Noise(DatapackResourceConfig):
    """Defines a normal noise.

    **NOTE:** The id of a noise affects the seed for calculation. To ensure that
    the seed does not change when modifying the values of the noise, use the
    following idiom to fix the id of the noise:
    ```
    n = Noise(-9, [1, 2, 3]).named("minecraft:be_fixed")
    ```
    
    **TIP:** To reference an existing noise, use `~.refer()`.

    Parameters:
        base_octave (int): Formerly `firstOctave`. Controls the base frequency of the noise. More negative values lead to more vast regions.
            The scale in blocks over which the noise changes significantly is approximately `2^(-base_octave)`.
            E.g. `-9` corresponds to ~512 blocks between two oppositely polarized areas.
            If `legacy_random_source` in the noise settings is true, it must be an integer less than or equal to 1,
            otherwise the value range is not unlimited.

        amplitudes (list[float]): Controls how detailed the noise is.
            Every amplitude adds an overlayed copy ("octave") of the noise half the scale of the octave before.
            The magnitude of the amplitudes are relative weight factors. A `0` skips the octave.
            The length of this list implicitly defines the `octave_count` of the noise.

        base_amplitude (float): A scale factor applied to the noise output. Defaults to 1.0.
            If `normalize` is True, this is the expected amplitude of the final output.
            If `normalize` is False, this is the amplitude of the first octave.

        normalize (bool | Literal["legacy"]): Controls how the output amplitude should be normalized. Defaults to True.
            - `True`: `base_amplitude` determines the final output range.
            - `False`: `base_amplitude` only scales the first octave.
            - `"legacy"`: Inherits older normalization behavior (often smaller range).

    ---
    [Minecraft Wiki Reference](https://minecraft.wiki/w/Noise) • [Wikipedia](https://en.wikipedia.org/wiki/Perlin_noise)
    """
    _resource_type: ClassVar = dft.NoiseDefinition

    base_octave: int
    amplitudes: list[float]
    base_amplitude: float = 1.0
    normalize: bool | Literal["legacy"] = True


    def build(self) -> dft.NoiseDefinition:
        if runtime.rho.datapack_version is not None and runtime.rho.datapack_version < 113:
            return dft.NoiseDefinition(base_octave=self.base_octave, amplitude_modifiers=self.amplitudes) 

        return dft.NoiseDefinition(
            base_octave=self.base_octave,
            base_amplitude=self.base_amplitude,
            normalize=self.normalize,
            octave_count=len(self.amplitudes),
            amplitude_modifiers=self.amplitudes if any(a != 1.0 for a in self.amplitudes) else None
        )
        
    def sample(
        self,
        xz_scale: float = 1,
        y_scale: float = 1,
        shift_x: AnyDensity = 0,
        shift_y: AnyDensity = 0,
        shift_z: AnyDensity = 0,
    ) -> Density:
        """Samples the noise.

        Parameters:
            noise (Noise): The noise to sample.
            xz_scale (float): Scales the X and Z coordinates before sampling. Higher values let the noise's structures appear smaller.
            y_scale (float): Scales the Y coordinate before sampling. Higher values let the noise's structures appear smaller.
                A `y_scale` of `0` will result in the noise sampled at `Y=0` for all `Y` of the density function, meaning that it effectively is 2D.
            shift_x (density function): Shifts the X coordinate before sampling.
            shift_y (density function): Shifts the Y coordinate before sampling.
            shift_z (density function): Shifts the Z coordinate before sampling.

        ---
        [Minecraft Wiki Reference](https://minecraft.wiki/w/Density_function#noise)
        """
        return noise(self, xz_scale=xz_scale, y_scale=y_scale, shift_x=shift_x, shift_y=shift_y, shift_z=shift_z)
    
    
    @classmethod
    def scaled(
        cls,
        xz_scale: int,
        y_scale: int,
        amplitudes: list[float],
        normalize: bool = True,
        shift_x: AnyDensity = 0,
        shift_y: AnyDensity = 0,
        shift_z: AnyDensity = 0,
    ) -> Density:
        """"""
        base_octave_f = -pymath.log(xz_scale, 2)
        base_octave = pymath.floor(base_octave_f)
        xz_modifier = 1 / (xz_scale / 2**-base_octave)
        y_modifier = 1 / (y_scale / 2**-base_octave)
        
        return Noise(
            base_octave=base_octave,
            amplitudes=amplitudes,
            normalize=normalize
        ).sample(
            xz_scale=xz_modifier,
            y_scale=y_modifier,
            shift_x=shift_x,
            shift_y=shift_y,
            shift_z=shift_z,
        )


@macro
def noise(
    noise: Noise,
    xz_scale: float = 1,
    y_scale: float = 1,
    shift_x: AnyDensity = 0,
    shift_y: AnyDensity = 0,
    shift_z: AnyDensity = 0,
) -> Density:
    """Samples a noise.

    Parameters:
        noise (Noise): The noise to sample.
        xz_scale (float): Scales the X and Z coordinates before sampling.
        y_scale (float): Scales the Y coordinate before sampling.
            A `y_scale` of `0` will result in the noise sampled at `Y=0` for all `Y` of the density function, meaning that it effectively is 2D.
        shift_x (density function): Shifts the X coordinate before sampling.
        shift_y (density function): Shifts the Y coordinate before sampling.
        shift_z (density function): Shifts the Z coordinate before sampling.

    ---
    [Minecraft Wiki Reference](https://minecraft.wiki/w/Density_function#noise)
    """
    @implementation(until=113)
    def noise_legacy():
        if shift_x.AST == shift_y.AST == shift_z.AST == Density(0).AST:
            return Density(dft.noise(noise.build(), xz_scale, y_scale))
        return Density(dft.shifted_noise(noise.build(), xz_scale, y_scale, shift_x.build(), shift_y.build(), shift_z.build()))
    
    @implementation
    def noise_modern():
        return Density(dft.noise(noise.build(), xz_scale, y_scale, shift_x.build(), shift_y.build(), shift_z.build()))


def blended_noise(
    xz_scale: float,
    y_scale: float,
    xz_factor: float,
    y_factor: float,
    smear_scale_multiplier: float,
) -> Density:
    """Samples a legacy noise.

    These noises are blocky in character, consisting of rectangular regions with varying value tendencies, interspersed with smaller, scattered structures.

    A scale of `1` corresponds to `12 blocks` of region width. At `0.5` the regions are almost indistinguishable.
    At higher scales, the repetition becomes clearly visible.

    Parameters:
        xz_scale (float between `0.001` and `1000.0`): Controls how often the block-like structures repeat in the XZ-plane.
        y_scale (float between `0.001` and `1000.0`): Controls how often the block-like structures repeat in the Y-axis.
        xz_factor (float between `0.001` and `1000.0`): Controls how much the small structures vary on the XZ-plane.
        y_factor (float between `0.001` and `1000.0`): Controls how much the small structures vary along the Y-axis.
        smear_scale_multiplier (float between `1.0` and `8.0`): Kinda affects how smooth the small structures are, but near to no impact on the structure.

    ---
    [Minecraft Wiki Reference](https://minecraft.wiki/w/Density_function#old_blended_noise)
    """
    return Density(
        dft.old_blended_noise(
            xz_scale, y_scale, xz_factor, y_factor, smear_scale_multiplier
        )
    )


@macro
def shift(argument: Noise) -> Density:
    """Samples a noise at `(x/4, y/4, z/4)`, then multiplies it by `4`.

    ---
    [Minecraft Wiki Reference](https://minecraft.wiki/w/Density_function#shift)
    """
    return Density(dft.shift(argument.build()))


@macro
def shift_a(argument: Noise) -> Density:
    """Samples a noise at `(x/4, 0, z/4)`, then multiplies it by `4`.

    ---
    [Minecraft Wiki Reference](https://minecraft.wiki/w/Density_function#shift_a)
    """
    return Density(dft.shift_a(argument.build()))


@macro
def shift_b(argument: Noise) -> Density:
    """Samples a noise at `(z/4, x/4, 0)`, then multiplies it by `4`.

    ---
    [Minecraft Wiki Reference](https://minecraft.wiki/w/Density_function#shift_b)
    """
    return Density(dft.shift_b(argument.build()))


@macro
def end_outer_islands() -> Density:
    """Samples a noise using a
    [special algorithm](https://mcsrc.dev/2/26.3/net/minecraft/world/level/levelgen/densityfunction/generator/EndIslandFunction#L52)
    that is used for the outer end islands. The minimum value is set to `-0.84375`,
    the maximum value to `0.5625`.
    
    ---
    [Minecraft Wiki Reference](https://minecraft.wiki/w/Density_function#end_outer_islands)
    """
    @implementation(since=113)
    def end_outer_islands():
        return Density(dft.end_outer_islands())


@macro
def end_islands() -> Density:
    """Samples a noise using a
    [special algorithm](https://mcsrc.dev/2/26.2/net/minecraft/world/level/levelgen/DensityFunctions#L532)
    that is used for the outer end islands. The minimum value is set to `-0.84375`,
    the maximum value to `0.5625`.
    """
    @implementation(until=113)
    def legacy():
        return Density(dft.end_islands())

    @implementation
    def modern():
        from rhombus.std.coords import distance_to_point, slice
        dist = distance_to_point((0, 0, 0), metric="euclidean")
        inner = (math.clamp(100.0 - dist, min=-100.0, max=80.0) - 8.0) * (1 / 128)
        inner_slice = slice(inner, y=0)
            
        return math.max(inner_slice, end_outer_islands())


@macro
def weird_scaled_sampler(
    input: AnyDensity,
    noise: Noise,
    rarity_value_mapper: Literal["type_1", "type_2"],
) -> Density:
    @implementation(until=104)
    def legacy():
        return Density(dft.weird_scaled_sampler(
            input=input.build(),
            noise=noise.build(),
            rarity_value_mapper=rarity_value_mapper,
        ))

    @implementation
    def modern():
        from rhombus.std.math import abs
        from rhombus.std.conditional import interval_select
        if rarity_value_mapper == "type_1":
            thresholds = [-0.5, 0.0, 0.5]
            factors = [0.75, 1.0, 1.5, 2.0]
        else: # type_2
            thresholds = [-0.75, -0.5, 0.5, 0.75]
            factors = [0.5, 0.75, 1.0, 2.0, 3.0]

        functions = [
            factor * abs(Density(noise(
                xz_scale=1.0 / factor,
                y_scale=1.0 / factor,
            )))
            for factor in factors
        ]

        return Density(interval_select(
            input=input.build(),
            thresholds=thresholds,
            functions=functions,
        ))
        
        
# ======// Random Number Sampler //==============================================================//


@macro
def random(
    a: AnyDensity = 0,
    b: AnyDensity = 1,
    *,
    seed_global: bool = False,
    uniform: bool = False,
    key: str = ...
) -> Density:
    """Returns a random number.

    **ATTENTION:** Every call to this function produces a new independent random number generator.
    To use the same random generator twice without using a transient variable, set the `key` parameter equally.

    Parameters:
        a (density function): Minimum allowed value (approximately).
        b (density function): Maximum allowed value (approximately).
        seed_global (bool): Whether the value should be equal for all coordinates in a world.
        uniform (bool): Whether the values should be distributed uniformly. Otherwise they
            will follow a normal distribution with a standard deviation of `(b-a)/3`.
        key (str): Identifier for the noise producing the random values.
    """
    # NOTE: The order of a and b is irrelevant
    key = key if key is not ... else str(uuid.uuid4()).replace("-", "")
    if not ":" in key:
        key = engine.IDENTIFIER_PREAMBLE + key
        
    # We sample a noise whose values differ significantly for each block without following a pattern
    n = noise(Noise(0, [1], base_amplitude=1, normalize=True).named(key), xz_scale=1 if not seed_global else 0, y_scale=1 if not seed_global else 0)
    
    sqrt2 = pymath.sqrt(2)
    
    if uniform:
        # The noise's values are distributed normally with a standard deviation of 1/3.
        # We perform Inverse Transform Sampling to redistribute the random values uniformly.
        return a + (b - a) * (1/2 + (math.distributions.erf(3/sqrt2 * n)) / (2 * pymath.erf(3/sqrt2)))
    return a + (b - a) * (0.5 * n + 0.5)


# ======// Cellular Noise //=====================================================================//

# IDEA: Make noises like this configuration classes like Noise with a .sample method?
# Original implementation by Annhilati
@macro
def cellular_noise(
    *,
    x_scale: int = 0,
    y_scale: int = 0,
    z_scale: int = 0,
    x_jitter: float = 0.9,
    y_jitter: float = 0.9,
    z_jitter: float = 0.9,
    mode: Literal["distance", "fast_edge_distance", "edge_distance", "distance_ratio", "value"] = "value",
    cell_value_mask: AnyDensity = random(-1, 1),
    condition: conditional.Condition | None = None,
    fallback_value: AnyDensity = 0.0,
    normalize: bool = True,
    upscale_cell_size: int = 1,
    key: str = ...
) -> Density:
    """Samples a dimension-agnostic jittered cellular noise.

    Active dimensions are determined by which of `x_scale`, `y_scale`, `z_scale` are > 0,
    supporting 1D, 2D (e.g. `xz`, `xy`, `yz`), and 3D (`xyz`) grids uniformly.

    Parameters:
        x_scale (int): Cell diameter on the X axis (`0` disables the X axis).
        y_scale (int): Cell diameter on the Y axis (`0` disables the Y axis).
        z_scale (int): Cell diameter on the Z axis (`0` disables the Z axis).
        x_jitter (float between 0 and 1): Jitter ratio along the X axis.
        y_jitter (float between 0 and 1): Jitter ratio along the Y axis.
        z_jitter (float between 0 and 1): Jitter ratio along the Z axis.
        mode ("distance" | "fast_edge_distance" | "edge_distance" | "distance_ratio" | "value"):
            - `"distance"`: Distance to nearest cell center (`F1`).
            - `"fast_edge_distance"`: Fast Worley `F2 - F1` border approximation.
            - `"edge_distance"`: Exact perpendicular Voronoi border distance.
            - `"distance_ratio"`: Ratio `F1 / F2` in `[0, 1]` (`0` at center, `1` on borders).
            - `"value"`: Value of `cell_value_mask` sampled at the nearest cell center.
        cell_value_mask (density function): Underlying density function sampled at cell centers when `mode` is `"value"`.
        condition (Condition | None): `rhombus.std.conditional.Condition` evaluated at the nearest
            jittered cell center. If it evaluates to false, `fallback_value` is returned instead.
        fallback_value (density function): Value returned when `condition` at the cell center is false.
        normalize (bool): If `True`, normalizes `"distance"`, `"fast_edge_distance"`, and `"edge_distance"` to `[0, 1]`.
            Otherwise distances are returned in blocks.
        upscale_cell_size (int): Reduces the number of samples to increase performance, trading off precision.
        key (str): Identifier for the noises producing the jitter.
    """
    from rhombus.std import coords # avoid circular import

    axis_specs: list[tuple[Literal["x", "y", "z"], int, float]] = [
        ("x", x_scale, x_jitter),
        ("y", y_scale, y_jitter),
        ("z", z_scale, z_jitter),
    ]
    for name, s, j in axis_specs:
        if s < 0:
            raise ValueError(f"{name}_scale must be >= 0, got {s}")
        if not 0 <= j <= 1:
            raise ValueError(f"{name}_jitter must be between 0 and 1, got {j}")

    active_axes = [(name, s, j) for name, s, j in axis_specs if s > 0]
    if not active_axes:
        raise ValueError("At least one axis scale (x_scale, y_scale, or z_scale) must be > 0.")

    active_map = {name: (s, j) for name, s, j in active_axes}
    unique_scales = {s for _, s, _ in active_axes}
    anisotropic_norm = (
        normalize
        and len(unique_scales) > 1
        and mode in ("distance", "fast_edge_distance", "edge_distance")
    )
    uniform_scale = next(iter(unique_scales)) if len(unique_scales) == 1 else max(unique_scales)

    # New randoms only for axes with non-zero jitter. Deactivate uniform to save performance.
    jitter_randoms: list[Density | None] = [
        random(-1, 1, uniform=False, key=f"{key}_{i}" if key is not ... else ...)
        if j > 0
        else None
        for i, (_, _, j) in enumerate(active_axes)
    ]

    def sample_grid_cell(df: Density, cx: int, cy: int, cz: int) -> Density:
        if cx == 1 and cy == 1 and cz == 1:
            return df
        return caching.upscale(
            df,
            x_cell_size=cx,
            y_cell_size=cy,
            z_cell_size=cz,
            x_mode="nearest_neighbor",
            y_mode="nearest_neighbor",
            z_mode="nearest_neighbor",
        )

    # Lossless upscale cell size: any divisor of both scale and 16 never crosses a grid or chunk boundary
    cell_x = pymath.gcd(active_map["x"][0], 16) if "x" in active_map else 16
    cell_y = pymath.gcd(active_map["y"][0], 16) if "y" in active_map else 64
    cell_z = pymath.gcd(active_map["z"][0], 16) if "z" in active_map else 16

    coord_builders = {"x": coords.x, "y": coords.y, "z": coords.z}
    coords_vec = math.linalg.DensityVector(
        caching.cache(coord_builders[axis]()) for axis, _, _ in active_axes
    )

    def get_jitter(r: Density | None, pin_kwargs: dict[str, AnyDensity], s: int, j: float) -> Density:
        if r is None or j == 0:
            return Density(0)
        max_jitter = (s / 2) * j
        raw = coords.domain_pin(r, **pin_kwargs) # No caching since it would be bypassed
        return sample_grid_cell(math.clamp(raw * 2.5, -1.0, 1.0) * max_jitter, cell_x, cell_y, cell_z)

    # Pre-partition cell origins so all neighbor lookups share the floor division
    base = math.linalg.DensityVector(
        Density.partitioned(sample_grid_cell((coords_vec[i] // s) * s, cell_x, cell_y, cell_z))
        for i, (_, s, _) in enumerate(active_axes)
    )

    cond_mask: Density | None = None
    if condition is not None:
        if not isinstance(condition, conditional.Condition):
            raise TypeError(f"Expected Condition or None for 'condition', got {type(condition).__name__}")
        cond_mask = condition.then(1.0).otherwise(0.0)

    distances_sq: list[Density] = []
    deltas: list[math.linalg.DensityVector] = []
    cell_values: list[Density] = []
    cell_conditions: list[Density] = []

    for offsets in itertools.product((-1, 0, 1), repeat=len(active_axes)):
        center = math.linalg.DensityVector(
            base[i] + offsets[i] * s + s / 2
            for i, (_, s, _) in enumerate(active_axes)
        )
        pin_kwargs: dict[str, AnyDensity] = {"x": 0, "y": 0, "z": 0} | {
            axis: center[i] for i, (axis, _, _) in enumerate(active_axes)
        }
        dj = math.linalg.DensityVector(
            get_jitter(jitter_randoms[i], pin_kwargs, s, j)
            for i, (_, s, j) in enumerate(active_axes)
        )

        jittered_center = center + dj
        delta = jittered_center - coords_vec
        if anisotropic_norm:
            delta = math.linalg.DensityVector(
                delta[i] / (s / 2) for i, (_, s, _) in enumerate(active_axes)
            )

        if mode == "edge_distance":
            # Cache delta components so Pass 1 (delta_min) and Pass 2 (bisector distance) share jittered centers
            delta = delta.map(lambda c: Density.partitioned(caching.cache(c)))
            deltas.append(delta)

        # Squared Euclidean distance avoids sqrt in min(); cache for min() + equals()
        dist_sq = Density.partitioned(caching.cache(math.sum(*(c ** 2 for c in delta))))
        distances_sq.append(dist_sq)

        if mode == "value":
            val = sample_grid_cell(coords.domain_pin(cell_value_mask, **pin_kwargs), cell_x, cell_y, cell_z)
            cell_values.append(Density.partitioned(val))

        if cond_mask is not None:
            cond_pin_kwargs: dict[str, AnyDensity] = {"x": 0, "y": 0, "z": 0} | {
                axis: jittered_center[i] for i, (axis, _, _) in enumerate(active_axes)
            }
            cond_val = sample_grid_cell(
                coords.domain_pin(cond_mask, **cond_pin_kwargs), cell_x, cell_y, cell_z
            )
            cell_conditions.append(Density.partitioned(cond_val))

    def _select_by_min_dist(values: list[Density], min_dist_sq: Density) -> Density:
        # Build the range_choice chain directly (matching Relation.EQUALS) instead of Causality.otherwise()
        # so 3D (27 neighbors) avoids repeated cache_where/walk passes over chained References.
        acc = values[-1]
        for dist_sq, val in reversed(list(zip(distances_sq[:-1], values[:-1]))):
            acc = conditional.range_choice(
                input=dist_sq - min_dist_sq,
                min_inclusive=0.0,
                max_exclusive=1e-7,
                when_in_range=val,
                when_out_of_range=acc,
            )
        return acc

    if mode == "distance":
        min_dist_sq = Density.partitioned(caching.cache(math.min(*distances_sq)))
        # Euclidean distance to cell center in blocks, optionally normalized by half-cell radius
        result = math.sqrt(min_dist_sq)
        if normalize and not anisotropic_norm:
            result = result / (uniform_scale / 2)

    elif mode in ("fast_edge_distance", "distance_ratio"):
        # Branchless running (F1^2, F2^2) pass avoids range_choice trees and extra noise samples
        d0, d1 = distances_sq[0], distances_sq[1]
        m1 = Density.partitioned(caching.cache(math.min(d0, d1)))
        m2 = math.max(d0, d1)

        for i, d in enumerate(distances_sq[2:], start=2):
            m2 = math.min(m2, math.max(m1, d))
            if i < len(distances_sq) - 1:
                m1 = Density.partitioned(caching.cache(math.min(m1, d)))
            else:
                m1 = math.min(m1, d)

        if mode == "distance_ratio":
            result = math.sqrt(m1 / m2)
        else:
            # F2 - F1 approximates 2x perpendicular border distance in blocks
            divisor = 2 if (not normalize or anisotropic_norm) else uniform_scale
            result = (math.sqrt(m2) - math.sqrt(m1)) / divisor

    elif mode == "edge_distance":
        min_dist_sq = Density.partitioned(caching.cache(math.min(*distances_sq)))
        delta_min = math.linalg.DensityVector(
            Density.partitioned(
                caching.cache(_select_by_min_dist([d[axis] for d in deltas], min_dist_sq))
            )
            for axis in range(len(deltas[0]))
        )

        # Use pow(..., 2) instead of a literal so Deepslate's static range analyzer does not
        # collapse RangeChoice.range() to [fallback_sq, fallback_sq] when div() yields NaI.
        fallback_sq = Density(8.0 if anisotropic_norm else float(uniform_scale * 4)) ** 2

        edge_dists_sq: list[Density] = []
        for delta_j, dist_sq in zip(deltas, distances_sq):
            diff = delta_j - delta_min
            diff_sq = Density.partitioned(caching.cache(math.sum(*(c ** 2 for c in diff))))
            # Guard diff_sq == 0 for the winning cell itself (0/0) without touching true edge ties
            edge_dist_sq = conditional.range_choice(
                input=diff_sq,
                min_inclusive=-1e-6,
                max_exclusive=1e-6,
                when_in_range=fallback_sq,
                when_out_of_range=((dist_sq - min_dist_sq) ** 2) / (4 * diff_sq),
            )
            edge_dists_sq.append(edge_dist_sq)

        result = math.sqrt(math.min(*edge_dists_sq))
        if normalize and not anisotropic_norm:
            result = result / (uniform_scale / 2)

    elif mode == "value":
        min_dist_sq = Density.partitioned(caching.cache(math.min(*distances_sq)))
        result = _select_by_min_dist(cell_values, min_dist_sq)

    else:
        raise ValueError(f"Unsupported cellular_noise mode: {mode!r}")

    if cond_mask is not None:
        cond_min_dist_sq = (
            min_dist_sq
            if mode not in ("fast_edge_distance", "distance_ratio")
            else Density.partitioned(caching.cache(math.min(*distances_sq)))
        )
        winning_cond = _select_by_min_dist(cell_conditions, cond_min_dist_sq)
        result = conditional.range_choice(
            input=winning_cond,
            min_inclusive=0.5,
            max_exclusive=1.5,
            when_in_range=result,
            when_out_of_range=fallback_value,
        )

    out_y_cell = 64 if "y" not in active_map else upscale_cell_size
    if upscale_cell_size > 1 or "y" not in active_map:
        result = sample_grid_cell(result, upscale_cell_size, out_y_cell, upscale_cell_size)

    return caching.cache_where(result, targets=[cell_value_mask]) if mode == "value" else result