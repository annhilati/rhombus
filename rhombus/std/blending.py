__all__ = ["beardifier", "blend_alpha", "blend_density", "blend_offset"]

from rhombus.std.builtin.density import Density, AnyDensity
from rhombus.std.builtin.macros import macro
from rhombus.library.vanilla import density_function_types as dft


@macro
def beardifier() -> Density:
    """Adds [beards](https://minecraft.wiki/w/Structure_definition) to structures.

    **NOTE:** Its value is added to the `final_density` noise router automatically.
    Adding more instances additionally increases the beards' size.

    ---
    [Minecraft Wiki Reference](https://minecraft.wiki/w/Density_function#beardifier)
    """
    return Density(dft.beardifier())


@macro
def blend_alpha() -> Density:
    """Returns the weight value used for blending with chunks generated in 1.17.1 or earlier.

    Returns the blending weight dynamically based on the current position relative to chunks generated in older versions. 
    The value lies within the range `[0.0, 1.0]` and determines how strongly the terrain should interpolate. 
    Far away from old chunk borders, this produces a constant value of `1.0`.

    ---
    [Minecraft Wiki Reference](https://minecraft.wiki/w/Density_function#blend_alpha)
    """
    return Density(dft.blend_alpha())


@macro
def blend_offset() -> Density:
    """Returns the height offset used for blending with chunks generated in 1.17.1 or earlier.

    Calculates the positional shift necessary to align new terrain generation with the height of bordering old chunks. 
    This prevents sharp, unnatural cliffs at chunk borders by raising or lowering the terrain appropriately. 
    Far away from old chunk borders, this produces a constant value of `0.0`.

    ---
    [Minecraft Wiki Reference](https://minecraft.wiki/w/Density_function#blend_offset)
    """
    return Density(dft.blend_offset())


@macro
def blend_density(df: AnyDensity) -> Density:
    """Applies terrain blending transformations to a density function to blend with chunks generated in 1.17.1 or earlier.

    Takes a target density function and modifies its output near the borders of old chunks.
    This ensures that terrain features like caves or mountains smoothly transition and stitch together with the old terrain.
    If the current block is not near an old chunk border, this simply returns the unmodified value of the input density function.

    In contrast to `blend_alpha()` and `blend_offset()`, this is used to finely blend 3-dimensional structures,
    while the former are used to blend on a 2-dimensional macroscopic scale.

    ---
    [Minecraft Wiki Reference](https://minecraft.wiki/w/Density_function#blend_density)
    """
    return Density(dft.blend_density(df.build()))