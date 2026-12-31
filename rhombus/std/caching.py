# Rename this module to 'performance' or 'optimization'?

__all__ = [
    "cache",
    "cache_2d",
    "flat_cache",
    "cache_all_in_cell",
    "upscale",
    "optimize",
    "cache_where",
]

from typing import Literal, Callable, Iterable
import warnings

from rhombus.core.data.density_function import DensityFunction
from rhombus.library.vanilla import density_function_types as dft
from rhombus.std.builtin.density import Density, AnyDensity
from rhombus.std.builtin.macros import macro, implementation
from rhombus import engine


@macro
def cache(df: AnyDensity) -> Density:
    """If this density function is referenced repeatedly, it is only computed once per block position.

    **TIP:** Also consider `caching.optimize()` to automatically cache recurring parts of a density function.
    
    ---
    [Minecraft Wiki Reference](https://minecraft.wiki/w/Density_function#cache)
    """
    @implementation(until=118)
    def cache():
        return Density.partitioned(dft.cache(df.build()))
    @implementation
    def cache():
        return Density(dft.cache(df.build()))


@macro
def cache_2d(df: AnyDensity) -> Density:
    """Memoizes the density function value for the last sampled horizontal (X, Z) column.

    ### Value Influence
    - **2D Functions:** Does not mathematically alter values if the wrapped function is purely
      two-dimensional (independent of Y).
    - **3D Functions:** When evaluated at multiple heights along the same vertical column, the
      value of whichever Y-coordinate was sampled first is cached and returned for all subsequent
      heights at that (X, Z) position.

    ### Performance & Access Mechanism
    - Maintains a single-entry cache storing the most recently evaluated horizontal position
      and its computed value.
    - As the terrain generator iterates vertically through a column, repeated evaluations at the
      same horizontal coordinates result in an immediate O(1) cache hit, bypassing evaluation of
      the underlying expression tree.
    - Extremely lightweight memoization intended for expensive horizontal noise pipelines
      (such as continentalness, erosion, ridges, or coordinate offsets) evaluated across many vertical blocks.

    **INFO:** In datapack versions 118 and above, falls back to `cache` (identical for 2D functions; does not cache across Y for 3D functions).

    ---
    [Minecraft Wiki Reference](https://minecraft.wiki/w/Density_function#cache_2d)
    """
    @implementation(until=118)
    def cache_2d():
        return Density.partitioned(dft.cache_2d(df.build()))

    @implementation
    def cache_2d():
        warnings.warn(
            "In datapack versions 118 and above 'cache_2d' is no longer available. "
            "Falling back to 'cache' (exact for 2D functions, but does not cache across Y for 3D functions)."
        )
        return Density(dft.cache(df.build()))


@macro
def flat_cache(df: AnyDensity) -> Density:
    """Flattens the density function onto a horizontal 2D slice at Y = 0 and caches values in a chunk-wide quart grid.

    ### Value Influence
    - **Quart Quantization (4×4 blocks):** Evaluates coordinates at quart resolution (`QuartPos.fromBlock(x)`,
      i.e. `x >> 2` and `z >> 2`). All blocks within the same 4×4 horizontal column receive identical values,
      producing a stepped, blocky staircase pattern if sampled directly per block.

    ### Performance & Access Mechanism
    - Precomputes an array of size `(noiseSizeXZ + 1) * (noiseSizeXZ + 1)` covering the chunk's quart bounds
      upon chunk noise sampler initialization.
    - Subsequent samplings during chunk generation perform an O(1) array lookup with zero re-computation.
    - Ideal for chunk-wide 2D terrain properties (continents, erosion, biome parameters) that are queried thousands
      of times across the chunk.

    **INFO:** In datapack versions 118 and above, falls back to `cache` without 4×4 quart quantization or Y = 0 flattening.

    ---
    [Minecraft Wiki Reference](https://minecraft.wiki/w/Density_function#flat_cache)
    """
    @implementation(until=118)
    def flat_cache():
        return Density.partitioned(dft.flat_cache(df.build()))

    @implementation
    def flat_cache():
        warnings.warn(
            "In datapack versions 118 and above 'flat_cache' is no longer available. "
            "Falling back to 'cache' (4x4 quart quantization and Y=0 flattening are not applied)."
        )
        return Density(dft.cache(df.build()))


@macro
def cache_all_in_cell(df: AnyDensity) -> Density:
    """Precomputes and caches all density values for every block coordinate within the current interpolation cell.

    ### Value Influence
    - **No Value Change:** Does not alter the mathematical evaluation of the density function at any
      3D position (X, Y, Z). Returns the exact underlying value for every block.

    ### Performance & Access Mechanism
    - In Minecraft's terrain generation pipeline, chunks are partitioned into 3D interpolation cells
      (e.g. 4×8×4 blocks in the Overworld, 8×4×8 in The End).
    - `cache_all_in_cell` allocates a cell-sized buffer (e.g. 4 × 8 × 4 = 128 doubles).
    - Upon entering a cell (or on the first sample within it), values for all block coordinates inside the cell
      are computed and cached. Subsequent queries at any coordinate inside that cell hit the buffer in O(1) time.
    - Highly advantageous for complex, compute-intensive 3D density function subtrees that are referenced multiple
      times per block during different stages within the same cell (such as carving, surface checks, or branching math).
    - The buffer is invalidated and re-evaluated whenever the noise sampler transitions into a new interpolation cell.

    **INFO:** In datapack versions 118 and above, falls back to `cache` with equivalent per-block semantics.

    ---
    [Minecraft Wiki Reference](https://minecraft.wiki/w/Density_function#cache_all_in_cell)
    """
    @implementation(until=118)
    def cache_all_in_cell():
        return Density.partitioned(dft.cache_all_in_cell(df.build()))

    @implementation
    def cache_all_in_cell():
        return Density(dft.cache(df.build()))


@macro
def upscale(
    df: AnyDensity,
    x_cell_size: int = 4,
    y_cell_size: int = 8,
    z_cell_size: int = 4,
    x_mode: Literal["nearest_neighbor", "interpolate_linear", "interpolate_cosine", "interpolate_cubic", "b_spline_cubic"] = "interpolate_linear",
    y_mode: Literal["nearest_neighbor", "interpolate_linear", "interpolate_cosine", "interpolate_cubic", "b_spline_cubic"] = "interpolate_linear",
    z_mode: Literal["nearest_neighbor", "interpolate_linear", "interpolate_cosine", "interpolate_cubic", "b_spline_cubic"] = "interpolate_linear",
) -> Density:
    """Samples the input function at a reduced resolution, and interpolates on each axis with the specified modes.
    
    ### Modes:
    - `nearest_neighbor`: Samples once at each cell start (per axis). Does not interpolate. Values are equal for all coordinates in the cell.
    - `interpolate_linear`: Samples once at each cell's start and end (per axis).
        Interpolates piecewise with linear functions. Thus across cells the derivative will jump.
    - `interpolate_cosine`: Samples once at each cell's start and end (per axis).
        Interpolates piecewise with half a period cosine functions, where the two points have a derivative of `0`.
    - `interpolate_cubic`: Samples at the start of the previous cell, the current
        cell and two cells ahead (per axis). Interpolates piecewise with Catmuul-Rom splines.
    - `b_spline_cubic`: Samples at the start of the previous cell, the current
        cell and two cells ahead (per axis). Interpolates piecewise with uniform cubic B-splines.
        Values are slightly deviated from, but transitions across multiple cells are smooth.
    
    Upscaling is performed by axis in order: X, Z, then Y (Z, X, then Y before datapack version 128.1).

    **INFO:** Mode specifications only take effect starting with datapack version 125.
    
    **INFO:** Cell size specifications only take effect starting with datapack version 118.
    For versions below, the cell size is derived from the noise settings. The effective cell sizes for the vanilla dimensions are (in X-Y-Z order):
    - Overworld: 4×8×4
    - Nether: 4×8×4
    - The End: 8×4×8
    
    ---
    [Minecraft Wiki Reference](https://minecraft.wiki/w/Density_function#upscale)
    """
    @implementation(until=118)
    def interpolated():
        if any(mode != "interpolate_linear" for mode in (x_mode, y_mode, z_mode)):
            warnings.warn("In datapack versions before 125 the interpolation mode cannot be set. A procedure identical to the 'interpolate_linear' mode will be used instead.")
        warnings.warn("In datapack versions before 118 the interpolation cell size is derived from the noise settings. Passed cell size parameters will not take effect.")
        return Density.partitioned(dft.interpolated(df.build())) # this should not be cached because it worsens performance
    
    @implementation(until=125)
    def interpolated():
        if any(mode != "interpolate_linear" for mode in (x_mode, y_mode, z_mode)):
            warnings.warn("In datapack versions before 125 the interpolation mode cannot be set. A procedure identical to the 'interpolate_linear' mode will be used instead.")
        if x_cell_size != z_cell_size:
            raise ValueError("In datapack versions before 125 the cell sizes for the X and Z axes must be identical.")
        return Density.partitioned(dft.interpolated(df.build(), cell_size_xz=x_cell_size, cell_size_y=y_cell_size)) # this should not be cached because it worsens performance
    
    @implementation
    def upscale():
        return Density(dft.upscale(
            df.build(),
            x=dft.AxisScaling(x_mode, x_cell_size),
            y=dft.AxisScaling(y_mode, y_cell_size),
            z=dft.AxisScaling(z_mode, z_cell_size),
        ))


@macro
def optimize(
    df: AnyDensity,
    *,
    cache_insertion: bool = True,
    cacher: Callable[[AnyDensity], Density] = cache,
    cache_eligible_size: int = 12, # perhaps this would be better to hardcode?
    constant_folding: bool = NotImplemented,
    algebraic_reassociation: bool = NotImplemented,
    dead_code_elimination: bool = NotImplemented,
) -> Density:
    """Optimizes a `Density` by automatically caching recurring expensive or large subtrees.

    Parameters:
        cache_insertion (bool): Whether to insert caches to deduplicate redundant calculations.
        cacher (AnyDensity -> Density): Macro that applies caches.
        cache_eligible_size (int): Minimum number of subnodes a function part needs to have to be cached.
        constant_folding (bool): Whether to combine constant values arithmetically in compiletime.
        algebraic_reassociation (bool): Whether to optimize algebraic relations to facilitate constant folding.
        dead_code_elimination (bool): Whether to remove branches of conditional functions that will never be run.
    """
    working: DensityFunction = df.build()
    if algebraic_reassociation is not NotImplemented and algebraic_reassociation:
        raise NotImplementedError("Algebraic Reassociation is not implemented yet")
    if constant_folding is not NotImplemented and constant_folding:
        raise NotImplementedError("Constant folding is not implemented yet")
    if dead_code_elimination is not NotImplemented and dead_code_elimination:
        raise NotImplementedError("Dead code elimination is not implemented yet")
    if cache_insertion:
        working = engine.insert_caches(
            working,
            engine.Conditions.occurrences_satisfy(lambda n: n >= 2),
            engine.Conditions.any_of(
                engine.Conditions.is_expensive(),
                engine.Conditions.size_satisfies(lambda n: n >= cache_eligible_size),
            ),
            wrapper=lambda n: cacher(n).build(),
            unwrap_references=True
        )[0]
    return Density(working)


@macro
def cache_where(
    df: AnyDensity,
    targets: Iterable[AnyDensity] = (),
    *,
    min_size: int = 12,
    min_occurrences: int = 2,
    cacher: Callable[[AnyDensity], Density] = cache,
) -> Density:
    """Wraps recurring `targets` inside a `Density` with `cacher`.

    For more general predicate-based caching (e.g. by node type), use `rhombus.engine.insert_caches`.

    Parameters:
        targets (Iterable[AnyDensity]): Nodes to wrap when they occur at least `min_occurrences` times.
        min_size (int): Minimum number of subnodes a target needs to have unless it contains an expensive node.
        min_occurrences (int): Minimum number of occurrences in the density tree for the wrapper to be applied.
        cacher (AnyDensiy -> Density): Wrapper that is applied around matching nodes.
    """
    targets_list = [n.AST if isinstance(n, Density) else Density(n).AST for n in targets]
    if not targets_list:
        return df

    conditions: list[engine.CacheCondition] = [
        engine.Conditions.is_one_of(targets_list),
        engine.Conditions.occurrences_satisfy(lambda n: n >= min_occurrences),
        engine.Conditions.any_of(
            engine.Conditions.is_expensive(),
            engine.Conditions.size_satisfies(lambda n: n >= min_size),
        ),
    ]

    return Density(
        engine.insert_caches(
            df.build(),
            *conditions,
            wrapper=lambda n: cacher(n).build(),
            unwrap_references=False,
        )[0]
    )
