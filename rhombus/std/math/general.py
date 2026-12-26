"""Module for general mathematical functions and constants."""

__all__ = [
    "Infinity",
    "NaN",
    "e",
    "constant",
    "sum",
    "prod",
    "add",
    "sub",
    "mul",
    "div",
    "squeeze",
    "neg",
    "abs",
    "sqrt",
    "pow",
    "log",
    "lerp",
    "remap",
    "clamp",
    "min",
    "max",
    "smin",
    "smax",
    "round",
    "floor",
    "ceil",
    "truncate",
    "mod",
    "floordiv",
    "heaviside",
    "sign",
    "monus",
    "spline",
    "smoothstep",
]

import builtins as py_builtins

from rhombus.std.builtin.density import Density, AnyDensity
from rhombus.std.builtin.macros import macro, implementation
from rhombus.std import caching
from rhombus.library.vanilla import types as vt


# ======// Constants //==========================================================================//

Infinity = macro(lambda: Density(1) / 0, repr=lambda n: "Infinity")()
"Density equivalent to Java's `Float.POSITIVE_INFINITY`."

@macro(repr=lambda n: "NaN")
def _nan() -> Density:
    @implementation(until=111)
    def legacy():
        return Density(vt.mul(vt.constant(0.0), vt.reciprocal(vt.constant(0.0))))
    @implementation
    def modern():
        return Density(vt.sqrt(vt.constant(-1)))

NaN = _nan()
"""Density equivalent to Java's `Float.NaN`.

**NOTE:** All arithmetic operations with `NaN` will result in `NaN`. Before
chunk generation, `NaN` will be casted to `0.0` thus it will be interpreted 
as air.
"""

e = 2.7182818284590452 # 35360287471352662497757247093699959574966
"Euler's number `e` to 16 decimals."
sqrt2 = 1.4142135623730950 # 48801688724209
"The square root of 2 to 16 decimals."
phi = 1.6180339887498948 # 4820458683436563811772030917980576
"The golden ratio to 16 decimals."

def constant(value: float) -> Density:
    """Declares a constant float value."""
    return Density(value)


# ======// Arithmetic //==========================================================================//
# NOTE: The selection of functions here may not seem optimal, but some functions yield the
#       implementations for the operators of the Density class, which I figured are in good hands here.


@macro
def sum(*dfs: AnyDensity) -> Density:
    "Calculates the sum of any number of arguments."
    if len(dfs) == 0:
        return Density(0)
    if len(dfs) == 1:
        return dfs[0]

    it = iter(dfs)
    result = vt.add(next(it).build(), next(it).build())

    for x in it:
        result = vt.add(result, x.build())

    return Density(result)


@macro
def prod(*dfs: AnyDensity) -> Density:
    "Calculates the product of any number of arguments."
    if len(dfs) == 0:
        return Density(0)
    if len(dfs) == 1:
        return dfs[0]

    it = iter(dfs)
    result = vt.mul(next(it).build(), next(it).build())

    for x in it:
        result = vt.mul(result, x.build())

    return Density(result)


@macro(repr=lambda n: f"({' + '.join(repr(a) for a in n.args)})" if n.args else "0")
def add(*dfs: AnyDensity) -> Density:
    """Calculates the sum of any number of arguments."""
    return sum(*dfs)


@macro(repr=lambda n: f"({n.args[0] if len(n.args) > 0 else n.kwargs["minuend"]!r} - {n.args[1] if len(n.args) > 1 else n.kwargs["subtrahend"]!r})")
def sub(minuend: AnyDensity, subtrahend: AnyDensity) -> Density:
    """Caluclates the difference of two arguments."""
    @implementation(until=111)
    def sub():
        return Density(vt.add(minuend.build(), vt.mul(-1, subtrahend.build())))
    @implementation
    def sub():
        return Density(vt.sub(minuend.build(), subtrahend.build()))


@macro(repr=lambda n: f"({' * '.join(repr(a) for a in n.args)})" if n.args else "0")
def mul(*dfs: AnyDensity) -> Density:
    """Calculates the product of any number of arguments."""
    return prod(*dfs)


@macro(repr=lambda n: f"({n.args[0] if len(n.args) > 0 else n.kwargs["dividend"]!r} / {n.args[1] if len(n.args) > 1 else n.kwargs["divisor"]!r})")
def div(dividend: AnyDensity, divisor: AnyDensity) -> Density:
    """Calculates the quotient of two arguments."""
    @implementation(until=111)
    def div():
        if isinstance(divisor_build := divisor.build(), vt.constant):
            return dividend * Density(1 / divisor_build.value)
        if isinstance(dividend_build := dividend.build(), vt.constant) and dividend_build.value == 1:
            return Density(vt.reciprocal(divisor_build))
        return Density(vt.mul(dividend.build(), vt.reciprocal(divisor.build())))
    @implementation
    def div():
        if isinstance(dividend_build := dividend.build(), vt.constant) and dividend_build.value == 1:
            return Density(vt.reciprocal(divisor.build()))
        return Density(vt.div(dividend.build(), divisor.build()))


@macro
def reciprocal(df: AnyDensity) -> Density:
    """Returns the reciprocal value of the input."""
    return Density(vt.reciprocal(df.build()))


@macro
def squeeze(df: AnyDensity) -> Density:
    return Density(vt.squeeze(df.build()))


@macro
def abs(df: AnyDensity) -> Density:
    """Returns the absolute value of the input."""
    return Density(vt.abs(df.build()))


@macro(repr=lambda n: f"- {n.args[0] if len(n.args) > 0 else n.kwargs["df"]!r}")
def neg(df: AnyDensity) -> Density:
    """Negates the values of the input."""
    @implementation(until=111)
    def neg():
        return df * -1
    
    @implementation
    def neg():
        return Density(vt.negate(df.build()))


@macro(repr=lambda n: f"({n.args[0] if len(n.args) > 0 else n.kwargs["base"]!r} ** {n.args[1] if len(n.args) > 1 else n.kwargs["exponent"]!r})")
def pow(base: AnyDensity, exponent: AnyDensity) -> Density:
    """Raises the input to an arbitrary power. Since `exponent` can be a fraction, roots can also be calculated.
    
    **INFO:** In datapack versions below 113, only integer exponents are supported.
    """
    @implementation(until=113)
    def pow():
        built_exponent = exponent.build()
        if not isinstance(built_exponent, vt.constant):
            raise ValueError("Can only raise to integer powers in datapack versions below 113")
        if 0 <= py_builtins.abs(built_exponent.value) <= 3:
            result = {
                0: Density(vt.constant(1)),
                1: base,
                2: Density(vt.square(base.build())),
                3: Density(vt.cube(base.build()))
            }[py_builtins.int(built_exponent.value)]
        else:
            result = base
            for _ in range(py_builtins.abs(built_exponent.value) - 1):
                result = Density(vt.mul(result.build(), base.build()))
        if built_exponent.value < 0:
            result = Density(vt.reciprocal(result.build()))
        return result
    
    @implementation
    def pow():
        if exponent.AST == Density(0.5).AST:
            return Density(vt.sqrt(base.build()))
        return Density(vt.pow(base.build(), exponent.build()))


@macro
def sqrt(df: AnyDensity) -> Density:
    """Calculates the square root of the input.
    
    **INFO:** Only available in datapack versions starting with 113.
    In versions before that, use `math.expensive.sqrt()` for an expensive approximation.
    """
    @implementation(since=113)
    def sqrt():
        return Density(vt.sqrt(df.build()))


@macro
def log(df: AnyDensity, *, base: AnyDensity = e) -> Density:
    """Calculates the logarithm of the input to an arbitrary base.
    
    **INFO:** Only available in datapack versions starting with 113.
    In versions before that, use `math.expensive.ln()` for an expensive approximation.
    """
    @implementation(since=113)
    def log():
        if base.AST == Density(e).AST:
            return Density(vt.log(df.build()))
        return Density(vt.log(df.build())) / Density(vt.log(base.build()))


@macro
def lerp(first: AnyDensity, second: AnyDensity, alpha: AnyDensity) -> Density:
    """Performs linear interpolation between two values.
    Returns the value that is to `first` and `second` as `alpha` is to `0` and `1`.
    """
    @implementation(until=111)
    def lerp():
        return first + alpha * (second - first)
    @implementation
    def lerp():
        return Density(vt.lerp(alpha=alpha.build(), first=first.build(), second=second.build()))


@macro
def remap(df: AnyDensity, input_anchors: tuple[AnyDensity, AnyDensity], output_anchors: tuple[AnyDensity, AnyDensity]) -> Density:
    """Linearly transforms a density function using two anchor points."""
    if input_anchors[0].AST == input_anchors[1].AST or output_anchors[0].AST == output_anchors[1].AST:
        raise ValueError("Anchors must be distinct")
    return lerp(first=output_anchors[0], second=output_anchors[1], alpha=(df - input_anchors[0]) / (input_anchors[1] - input_anchors[0]))


# ======// Ordering //===========================================================================//


@macro
def clamp(df: AnyDensity, min: AnyDensity, max: AnyDensity) -> Density:
    """Limits the values of the input to the range `[min, max]`."""
    built_min = min.build()
    built_max = max.build()
    if isinstance(built_min, vt.constant) and isinstance(built_max, vt.constant):
        return Density(vt.clamp(df.build(), built_min.value, built_max.value))
    return Density(vt.max(max.build(), vt.min(min.build(), df.build())))


@macro
def min(*dfs: AnyDensity) -> Density:
    "Returns the minimum of any number of arguments."
    if len(dfs) == 0:
        return Density(0)
    if len(dfs) == 1:
        return dfs[0]

    it = iter(dfs)
    result = vt.min(next(it).build(), next(it).build())

    for x in it:
        result = vt.min(result, x.build())

    return Density(result)


@macro
def max(*dfs: AnyDensity) -> Density:
    "Returns the maximum of any number of arguments."
    if len(dfs) == 0:
        return Density(0)
    if len(dfs) == 1:
        return dfs[0]

    it = iter(dfs)
    result = vt.max(next(it).build(), next(it).build())

    for x in it:
        result = vt.max(result, x.build())

    return Density(result)


# Every pair uses the preceding expression twice. Four pairs fit inline
# before another step would exceed 16 copies of the first input in a file.
_MAX_INLINE_COPIES = 16


def _smooth_reduce(
    dfs: tuple[Density, ...], smoothing_factor: Density, degree: int, *, maximum: bool, partition: bool
) -> Density:
    if not dfs:
        return Density(0)
    if len(dfs) == 1:
        return dfs[0]

    result = dfs[0]
    copies = 1
    denominator = (2 * degree) * (smoothing_factor ** (degree - 1))
    for x in dfs[1:]:
        if partition and copies >= _MAX_INLINE_COPIES:
            # Resolve once so both branches reuse the same definition.
            result = Density(Density.partitioned(result).build())
            copies = 1
        diff_clamped = max(smoothing_factor - abs(result - x), 0.0)
        adjustment = (diff_clamped**degree) / denominator
        result = max(result, x) + adjustment if maximum else min(result, x) - adjustment
        copies *= 2
    return result


# Reference: https://www.youtube.com/watch?v=6Qb6QtC6QMs
@macro
def smax(
    *dfs: AnyDensity, smoothing_factor: AnyDensity = 0.1, degree: int = 3, partition: bool = False
) -> Density:
    """Calculates a smooth maximum of any number of arguments.

    This function uses a piecewise polynomial approximation to smooth out the hard
    edges of the regular `max()` function.

    Parameters:
        smoothing_factor (AnyDensity): Defines the interval `[-smoothing_factor, smoothing_factor]`
            around intersections where the blending occurs.
            Outside this distance, the function behaves exactly like the regular `max()`.
        degree (int): Polynomial degree used for the interpolation.
            Higher degrees yield smoother derivatives at the boundary.
        partition (bool): Split long reductions into generated files to bound JSON expansion.
            Use `.compile()` or `.implement()` to include these files. By default the result
            remains inline for `.as_dict()`.
    """
    return _smooth_reduce(dfs, smoothing_factor, degree, maximum=True, partition=partition)


# Reference: https://www.youtube.com/watch?v=6Qb6QtC6QMs
@macro
def smin(
    *dfs: AnyDensity, smoothing_factor: AnyDensity = 0.1, degree: int = 3, partition: bool = False
) -> Density:
    """Calculates a smooth minimum of any number of arguments.

    This function uses a piecewise polynomial approximation to smooth out the hard
    edges of the regular `min()` function.

    Parameters:
        smoothing_factor (AnyDensity): Defines the interval `[-smoothing_factor, smoothing_factor]`
            around intersections where the blending occurs.
            Outside this distance, the function behaves exactly like the regular `min()`.
        degree (int): Polynomial degree used for the interpolation.
            Higher degrees yield smoother derivatives at the boundary.
        partition (bool): Split long reductions into generated files to bound JSON expansion.
            Use `.compile()` or `.implement()` to include these files. By default the result
            remains inline for `.as_dict()`.
    """
    return _smooth_reduce(dfs, smoothing_factor, degree, maximum=False, partition=partition)


# ======// Rounding //============================================================================//


@macro
def round(df: AnyDensity, decimals: int = 0) -> Density:
    """Rounds the input to the nearest integer or a given decimal place."""
    @implementation(until=111)
    def round():
        if decimals:
            return (
                df * 10**decimals
                + constant(1.5 * 2**52)
                - constant(1.5 * 2**52)
            ) / 10**decimals
        return (
            df + constant(1.5 * 2**52) - constant(1.5 * 2**52)
        )
    
    @implementation
    def round():
        return Density(vt.round(df.build(), 10**-decimals))


@macro
def floor(df: AnyDensity, decimals: int = 0) -> Density:
    """Rounds the input down to the nearest integer or a given decimal place."""
    @implementation(until=111)
    def floor():
        if decimals:
            return round((df - 0.5) * 10**decimals) / 10**decimals
        return round(df - 0.5)
    
    @implementation
    def floor():
        return Density(vt.floor(df.build(), 10**-decimals))


@macro
def ceil(df: AnyDensity, decimals: int = 0) -> Density:
    """Rounds the input up to the nearest integer or a given decimal place."""
    @implementation(until=111)
    def ceil():
        if decimals:
            return round((df + 0.5) * 10**decimals) / 10**decimals
        return round(df + 0.5)
    
    @implementation
    def ceil():
        return Density(vt.ceil(df.build(), 10**-decimals))


@macro
def truncate(df: AnyDensity, decimals: int = 0) -> Density:
    """Truncates (rounding towards zero) the input to the nearest integer or a given decimal place."""
    @implementation(since=111)
    def truncate():
        return Density(vt.truncate(df.build(), 10**-decimals))


@macro(repr=lambda n: f"({n.args[0] if len(n.args) > 0 else n.kwargs["dividend"]!r} // {n.args[1] if len(n.args) > 1 else n.kwargs["divisor"]!r})")
def floordiv(dividend: AnyDensity, divisor: AnyDensity) -> Density:
    """Calculates the quotient of two arguments and discards the remainder."""
    return floor(dividend / divisor)


@macro(repr=lambda n: f"({n.args[0] if len(n.args) > 0 else n.kwargs["dividend"]!r} % {n.args[1] if len(n.args) > 1 else n.kwargs["modulus"]!r})")
def mod(dividend: AnyDensity, modulus: AnyDensity) -> Density:
    """Calculates the remainder of the division of two arguments."""
    return caching.cache_where(
        dividend - modulus * floor(dividend / modulus),
        targets=(dividend, modulus),
        min_size=5
    )


# ======// Step Functions //======================================================================//


@macro
def sign(df: AnyDensity) -> Density:
    """Returns `1.0` when the input is positive, `-1.0` when it's negative and itself when it's `0.0`."""
    @implementation(until=113)
    def sign():
        if df == 0:
            return Density(0)
        elif df < 0:
            return Density(-1)
        else:
            return Density(1)
        
    @implementation
    def sign():
        return Density(vt.sign(df.build()))


@macro
def heaviside(df: AnyDensity, *, at_zero: AnyDensity = 0.5) -> Density:
    "Returns `0.0` when the input is negative and `1.0` when it is positive."
    if df == 0:
        return at_zero
    elif df < 0:
        return 0
    else:
        return 1


@macro
def monus(minuend: AnyDensity, subtrahend: AnyDensity):
    """Returns `argument1 - argument2`, but when that's negative, returns `0.0` instead."""
    return max(minuend - subtrahend, 0.0)


# ======// Splines //============================================================================//


# TODO: Move to math.splines?
@macro
def spline(input: AnyDensity, points: list[tuple[float, AnyDensity, float]]) -> Density:
    """Computes the value for a density function on a cubic spline.

    The values of the points represent in order: `location`, `value` and `derivative`.

    For values beyond the outermost spline points, the value of the nearest spline point is returned.

    **NOTE:** If multiple spline points have the same location, for inputs less than the
    location, values aproaching the first defined value will be returned. For
    inputs equal to or greather than the location, values leaving the second
    defined values will be returned. ("first" and "second" refer to the order of their
    **definition** in `points`).

    **TIP:** Refer to `math.splines` to see advanced functions for working with splines.
    
    ---
    [Minecraft Wiki Reference](https://minecraft.wiki/w/Density_function#spline) • [Wikipedia](https://en.wikipedia.org/wiki/Cubic_Hermite_spline)
    """
    def convert_point(p: tuple[float, AnyDensity, float]):
        location, value, derivative = p
        value_build = value.build()
        
        if isinstance(value_build, vt.spline):
            value_build = value_build.spline
            
        return vt.SplinePoint(location, value_build, derivative)

    ast_points = [convert_point(p) for p in points]
    return Density(vt.spline(vt.SplineConfig(input.build(), ast_points)))


@macro
def smoothstep(
    argument: AnyDensity,
    domain: tuple[float, float] = (-1, 1),
    range: tuple[float, float] = (-1, 1),
) -> Density:
    """Performs a smoothstep transition of the input.

    The smoothstep curve rises smoothly from `yRange[0]` to `yRange[1]` while the
    input moves from `domain[0]` to `domain[1]`. Outside the latter interval the output
    is clamped to the respective boundary value.

    Parameters:
        domain ((float, float)): The input interval over which the smooth transition occurs.
        range ((float, float)): The output range of the transition.
            The function smoothly interpolates between these values inside domain.

    ---
    [Wikipedia](https://en.wikipedia.org/wiki/Smoothstep)
    """
    return spline(
        argument, [(domain[0], range[0], 0), (domain[1], range[1], 0)]
    )