"""Macros for working with 2-dimensional density functions."""

__all__ = ["flatten", "extrude_heightmap"]

from rhombus.std.builtin.density import Density, AnyDensity
from rhombus.std.builtin.macros import macro, implementation
from rhombus.std import coords, math


@macro
def flatten(df: AnyDensity) -> Density:
    """Reduces a density function to two dimensions by uniforming the values in an XZ-column for all Y-coordinates."""
    @implementation(until=118)
    def flatten():
        from rhombus.std.caching import upscale, flat_cache
        return upscale(flat_cache(df.build()))
    
    @implementation
    def flatten():
        return coords.slice(df, y=0) # flat_cache does this at Y=0


@macro
def extrude_heightmap(
    heightmap: AnyDensity,
    value_anchors: tuple[float, float],
    height_anchors: tuple[float, float],
) -> Density:
    """Creates a 3D density field by extruding a 2D heightmap along the Y-axis.

    This macro performs a linear remapping of the heightmap values from an
    input range to an output altitude range, then subtracts the current
    Y-coordinate to create a half-space gradient.

    **NOTE:** This only works if `heightmap` is truly 2-dimensional and
    returns equal values for all heights.

    Parameters:
        heightmap (density function): 2-dimensional density function representing abstract terrain height.
        value_anchors (tuple[float, float]): Two different values of the heightmap.
        height_anchors (tuple[float, float]): Heights the two `value_anchors` will be mapped to.
    """
    return math.remap(heightmap, value_anchors, height_anchors) - coords.y()