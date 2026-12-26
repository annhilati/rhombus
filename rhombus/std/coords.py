__all__ = [
    "gradient",
    "VerticalAnchor",
    "distance_to_point",
    "find_top_surface",
    "x",
    "y",
    "z",
    "chunk_x",
    "chunk_y",
    "chunk_z",
    "chunk_relative_x",
    "chunk_relative_y",
    "chunk_relative_z",
    "slice",
    "domain_shift",
    "domain_pin",
]

from math import ceil
from typing import Literal, Optional

from rhombus.library.vanilla.types import VerticalAnchor # re-export
from rhombus.library.vanilla import types as vt, legacy_types as lt
from rhombus.std.builtin.density import Density, AnyDensity
from rhombus.std.builtin.macros import macro, implementation
from rhombus.std import math, _unicoords

_coord_limit = 30 * 10**6
_gradient_value_limit = vt.literal_number_limit


# ======// Vanilla Coverage //====================================================================//

@macro
def gradient(
    axis: Literal["x", "y", "z"],
    from_coordinate: int | VerticalAnchor,
    to_coordinate: int | VerticalAnchor,
    from_value: float,
    to_value: float,
    tiling: Literal[
        "extrapolate", "clamp_to_edge", "repeat", "mirrored_repeat"
    ] = "extrapolate",
):
    """Creates a gradient between two coordinates along a given axis.

    **INFO**: In datapack versions before 125.1 VerticalAnchor specifications cannot be used for coordinates.

    **INFO**: In datapack versions before 113 only the Y-axis and the `clamp_to_edge` and `extrapolate` tiling modes can be used.
    
    Parameters:
        axis (Literal["x", "y", "z"]): The axis along which the gradient is defined.
        from_coordinate (int | VerticalAnchor): The starting coordinate of the gradient.
        to_coordinate (int | VerticalAnchor): The ending coordinate of the gradient.
        from_value (float): The value at the starting coordinate.
        to_value (float): The value at the ending coordinate.
        tiling (Literal["extrapolate", "clamp_to_edge", "repeat", "mirrored_repeat"]): The
            tiling method to use for coordinates outside the gradient range.
    """
    if (isinstance(from_coordinate, VerticalAnchor) or isinstance(to_coordinate, VerticalAnchor)) and axis != "y":
        raise ValueError("Vertical anchors can only be used with the Y-axis")
    
    if isinstance(from_coordinate, VerticalAnchor) and from_coordinate.type == "absolute":
        from_coordinate = from_coordinate.value
    if isinstance(to_coordinate, VerticalAnchor) and to_coordinate.type == "absolute":
        to_coordinate = to_coordinate.value

    if from_coordinate == to_coordinate:
        raise ValueError("from_coordinate and to_coordinate must not be equal")

    if tiling == "extrapolate" and isinstance(from_coordinate, int) and isinstance(to_coordinate, int):
        m = (to_value - from_value) / (to_coordinate - from_coordinate)
        b = from_value - m * from_coordinate
        # Match y()'s vertical range while covering the full horizontal world.
        limit = int(_gradient_value_limit) if axis == "y" else _coord_limit
        from_coordinate, to_coordinate = -limit, limit
        from_value, to_value = m * from_coordinate + b, m * to_coordinate + b
        tiling = "clamp_to_edge"

    # Scaling both endpoints together preserves the slope and intercept.
    scale = max(1, ceil(max(abs(from_value), abs(to_value)) / _gradient_value_limit))
    from_value /= scale
    to_value /= scale

    def scaled(node):
        return Density(node) * scale if scale != 1 else Density(node)

    @implementation(until=113)
    def y_clamped_gradient():
        if axis != "y":
            raise NotImplementedError(
                "Cannot provide gradients for the X- and Z-axis in datapack versions below 113"
            )
        if tiling != "clamp_to_edge":
            raise NotImplementedError(
                "Cannot provide gradients with tiling other than 'clamp_to_edge' in datapack versions below 113"
            )
        if isinstance(from_coordinate, VerticalAnchor) or isinstance(to_coordinate, VerticalAnchor):
            raise NotImplementedError(
                "Cannot provide gradients with vertical anchors in datapack versions below 125.1"
            )

        from_c, to_c = from_coordinate, to_coordinate
        from_v, to_v = from_value, to_value

        min_y = -4064
        max_y = 4062

        if from_c < min_y or from_c > max_y or to_c < min_y or to_c > max_y:
            m = (to_v - from_v) / (to_c - from_c)
            b = from_v - m * from_c

            new_from_c = max(min_y, min(max_y, from_c))
            new_to_c = max(min_y, min(max_y, to_c))

            if new_from_c == new_to_c:
                if from_c < min_y:
                    const_v = to_v if from_c < to_c else from_v
                else:
                    const_v = from_v if from_c < to_c else to_v
                return Density(const_v * scale)

            from_c, to_c = new_from_c, new_to_c
            from_v = m * from_c + b
            to_v = m * to_c + b

        return scaled(
            lt.y_clamped_gradient(from_c, to_c, from_v, to_v)
        )
        
    @implementation
    def gradient():
        # VerticalAnchor validation is done by the gradient and VerticalAnchor models
        return scaled(
            vt.gradient(axis, tiling, from_coordinate, to_coordinate, from_value, to_value)
        )


@macro
def distance_to_point(
    point: tuple[int, int, int],
    metric: Literal[
        "euclidean", "euclidean_squared", "manhattan", "chebyshev"
    ] = "euclidean",
) -> Density:
    """Returns the distance between the current coordinates and given point coordinates.

    Parameters:
        point (tuple[int, int, int]): The absolute (X, Y, Z) coordinates of the target point.
        metric (Literal["euclidean", "euclidean_squared", "manhattan", "chebyshev"]): The
            distance metric to use to calculate the distance.

    ![Visualization](https://minecraft.wiki/images/Distance_to_point_options.png?44fe6)

    ---
    [Minecraft Wiki Reference](https://minecraft.wiki/w/Density_function#distance_to_point)
    """
    @implementation(since=113)
    def distance_to_point():
        return Density(vt.distance_to_point(point, metric))


@macro
def find_top_surface(
    df: AnyDensity, start: AnyDensity = 320, stop: int = -64, step_size: int = 1
) -> Density:
    """Returns the topmost Y-coordinate in the column with the current X and Z-coordinates
    where the given density function evaluates to a value greater than `0`.

    The search starts at the Y-coordinate evaluated by `start` (rounded down to the nearest
    multiple of `step_size`) and steps downwards by `step_size` until it reaches `stop`.
    If a positive density is found during this scan, that Y-coordinate is returned. If no such
    position exists or the start is below `stop`, `stop` is returned.

    ---
    [Minecraft Wiki Reference](https://minecraft.wiki/w/Density_function#find_top_surface)
    """
    @implementation(since=82)
    def find_top_surface():
        return Density(
            vt.find_top_surface(df.build(), upper_bound=start.build(), lower_bound=stop, cell_height=step_size)
        )


# ======// Coordinates //=========================================================================//


@macro
def x() -> Density:
    """Returns the X-coordinate of the current block."""
    @implementation(until=113)
    def x():
        return _unicoords.coord_component(
            shift_x=0.99,
            shift_z=1.01,
            quad_shift_x=0.9821958456973294, # reciprocal of NormalNoise.INPUT_FACTOR
            quad_shift_z=0,
        )
        
    @implementation
    def x():
        # Note that minecraft:gradient only accepts values between ± 1'000'000
        # We cannot pair the ± 1'000'000 values with the ± 30'000'000 coordinates because that causes rounding errors
        P = 2**19
        fine = math.round(gradient(
            axis="x",
            from_coordinate=0,
            to_coordinate=P,
            from_value=0,
            to_value=P,
            tiling="repeat"
        ))
        k = math.round((gradient(
            axis="x",
            from_coordinate=-30_000_000,
            to_coordinate=30_000_000,
            from_value=-937_500,
            to_value=937_500,
            tiling="clamp_to_edge"
        ) * 32.0 - fine) / P)
        return k * P + fine


@macro
def y() -> Density:
    """Returns the Y-coordinate of the current block."""
    @implementation(until=113)
    def y():
        return gradient(
            axis="y",
            from_coordinate=-4062,
            to_coordinate=4062,
            from_value=-4062,
            to_value=4062,
            tiling="clamp_to_edge",
        )

    @implementation
    def y():
        # We don't use the implementation from x() and z() because worlds are not higher or lower than 1'000'000
        return gradient(
            axis="y",
            from_coordinate=-int(_gradient_value_limit),
            to_coordinate=int(_gradient_value_limit),
            from_value=-_gradient_value_limit,
            to_value=_gradient_value_limit,
            tiling="clamp_to_edge",
        )
        

@macro
def z() -> Density:
    """Returns the Z-coordinate of the current block."""
    @implementation(until=113)
    def z():
        return _unicoords.coord_component(
            shift_x=1.01,
            shift_z=0.99,
            quad_shift_x=0,
            quad_shift_z=0.9821958456973294, # reciprocal of NormalNoise.INPUT_FACTOR
        )

    @implementation
    def z():
        # Note that minecraft:gradient only accepts values between ± 1'000'000
        # We cannot pair the ± 1'000'000 values with the ± 30'000'000 coordinates because that causes rounding errors
        P = 2**19
        fine = math.round(gradient(
            axis="z",
            from_coordinate=0,
            to_coordinate=P,
            from_value=0,
            to_value=P,
            tiling="repeat"
        ))
        k = math.round((gradient(
            axis="z",
            from_coordinate=-30_000_000,
            to_coordinate=30_000_000,
            from_value=-937_500,
            to_value=937_500,
            tiling="clamp_to_edge"
        ) * 32.0 - fine) / P)
        return k * P + fine
        

# ======// Derived Coordinates //================================================================//


def chunk_x():
    """Returns the X-coordinate of the current chunk."""
    return math.floordiv(x(), 16)


def chunk_y():
    """Returns the Y-coordinate of the current chunk."""
    return math.floordiv(y(), 16)


def chunk_z():
    """Returns the Z-coordinate of the current chunk."""
    return math.floordiv(z(), 16)


def chunk_relative_x():
    """Returns the X-coordinate inside of the current chunk."""
    return math.mod(x(), 16)


def chunk_relative_y():
    """Returns the Y-coordinate inside of the current chunk."""
    return math.mod(y(), 16)


def chunk_relative_z():
    """Returns the Z-coordinate inside of the current chunk."""
    return math.mod(z(), 16)



# ======// Domain Warping //=====================================================================//


@macro
def slice(df: AnyDensity, *, x: Optional[int] = None, y: Optional[int] = None, z: Optional[int] = None) -> Density:
    """Fixes the coordinate of one or more axes for the given density function.

    When evaluating the resulting density, the specified `x`, `y`, or `z` coordinates will be used
    instead of the context's actual position in the world. This effectively extracts a 2D plane, a
    1D line, or a single point from the original density and projects it continuously along the sliced axes.

    ---
    [Minecraft Wiki Reference](https://minecraft.wiki/w/Density_function#slice)
    """
    @implementation(since=113)
    def slice():
        tree = df.AST.build()
        if x is not None:
            tree = vt.slice(input=tree, axis="x", coordinate=x)
        if y is not None:
            tree = vt.slice(input=tree, axis="y", coordinate=y)
        if z is not None:
            tree = vt.slice(input=tree, axis="z", coordinate=z)
        return Density(tree)


@macro
def domain_shift(df: AnyDensity, *, dx: AnyDensity = 0, dy: AnyDensity = 0, dz: AnyDensity = 0) -> Density:
    """Calculates the value of the input, but with shifted input coordinates for its evaluation.
    
    **NOTE:** The fractional parts of the shifts are truncated,
    such that computation context does not leave discrete block coordinates.
    
    **NOTE:** Caching inside of `domain_shift` does not work, because it uses
    an isolated evaluation context that bypasses caches.
    """
    @implementation(since=125.1)
    def domain_warp():
        offsets = [o.build() for o in (dx, dy, dz)]
        offsets = [None if isinstance(o, vt.constant) and o.value == 0 else o for o in offsets]
        if all(o is None for o in offsets):
            return df
        return Density(vt.domain_warp(df.build(), *offsets))


_axis_coordinates = {"x": x, "y": y, "z": z}

@macro
def domain_pin(df: AnyDensity, *, x: AnyDensity = ..., y: AnyDensity = ..., z: AnyDensity = ...) -> Density:
    """
    Calculates the value of the input, but for specific input coordinates.
    Omitted axes will use the coordinate values from the current block.

    **NOTE:** The fractional parts of the coordinates are truncated,
    such that computation context does not leave discrete block coordinates.
    
    **NOTE:** Caching inside of `domain_shift` does not work, because it uses
    an isolated evaluation context that bypasses caches.
    """
    fixed = {}
    offsets = {}
    for axis, pin in zip("xyz", (x, y, z)):
        if pin is ...:
            continue
        target = pin.build()
        if isinstance(target, vt.constant):
            fixed[axis] = int(target.value)
        else:
            # Truncating the offset instead would depend on the current position.
            offsets["d" + axis] = math.truncate(target) - _axis_coordinates[axis]()

    result = slice(df, **fixed) if fixed else df
    return domain_shift(result, **offsets) if offsets else result