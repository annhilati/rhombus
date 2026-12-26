from functools import cache as _cache
import math as pymath

from rhombus.std.builtin.density import Density, AnyDensity
from rhombus.std.builtin.macros import macro, implementation
from rhombus.std import caching, math


pi = 3.1415926535897932 # 38462643383279502884197169399375105820974944592307816406
"The constant `π` to 16 decimals."


_SAMPLE_GRIDS = {
    "sin": (pymath.sin, (0, 2 * pi), 5),
    "cos": (pymath.cos, (0, 2 * pi), 5),
    "atan": (pymath.atan, (-8, 8), 7),
    "tanh": (pymath.tanh, (-3.5, 3.5), 5),
    "asinh": (pymath.asinh, (-60, 60), 14),
}


@_cache
def _samples(name: str) -> tuple[tuple[float, float, float], ...]:
    # Only cache these fixed grids. The public sampler accepts arbitrary
    # callables and continues to return a fresh, mutable list.
    return tuple(math.splines.sample_spline_points(*_SAMPLE_GRIDS[name]))


# ======// Sinic Approximations //===============================================================//

@macro
def sin(df: AnyDensity) -> Density:
    return math.spline(df % (2 * pi), _samples("sin"))

@macro
def cos(df: AnyDensity) -> Density:
    return math.spline(df % (2 * pi), _samples("cos"))

# ======// Derived Trigonometric Functions //====================================================//

@macro
def tan(df: AnyDensity) -> Density:
    return caching.cache_where(sin(df) / cos(df), targets=(df,))

@macro
def cot(df: AnyDensity) -> Density:
    return caching.cache_where(cos(df) / sin(df), targets=(df,))

@macro
def sec(df: AnyDensity) -> Density:
    return 1 / cos(df)

@macro
def csc(df: AnyDensity) -> Density:
    return 1 / sin(df)

# ======// Inverse Trigonometric Functions //====================================================//

@macro
def arcsin(df: AnyDensity) -> Density:
    if -1 <= df <= 1:
        return caching.cache_where(arctan(df / (1 - df**2)**0.5), targets=(df,))
    else:
        return math.NaN

@macro
def arccos(df: AnyDensity) -> Density:
    return pi/2 - arcsin(df)

@macro
def arctan(df: AnyDensity) -> Density:
    return math.spline(df, _samples("atan"))

@macro
def arccot(df: AnyDensity) -> Density:
    return arctan(1/df)

@macro
def arcsec(df: AnyDensity) -> Density:
    if df <= -1:
        return pi - arctan((df**2 - 1)**0.5)
    elif df >= 1:
        return arctan((df**2 - 1)**0.5)
    else:
        return math.NaN

@macro
def arccsc(df: AnyDensity) -> Density:
    if df <= -1:
        return - arctan(1 / (df**2 - 1)**0.5)
    elif df >= 1:
        return arctan(1 / (df**2 - 1)**0.5)
    else:
        return math.NaN


# ======// Hyperbolic Trigonometric Functions //=================================================//

@macro
def sinh(df: AnyDensity) -> Density:
    @implementation(since=113)
    def sinh():
        return (math.e**df - math.e**(-df)) / 2

@macro
def cosh(df: AnyDensity) -> Density:
    @implementation(since=113)
    def cosh():
        return (math.e**df + math.e**(-df)) / 2

@macro
def tanh(df: AnyDensity) -> Density:
    @implementation(until=113)
    def tanh():
        return math.spline(df, _samples("tanh"))
    @implementation
    def tanh():
        return (math.e**df - math.e**(-df)) / (math.e**df + math.e**(-df))

@macro
def coth(df: AnyDensity) -> Density:
    @implementation(until=113)
    def coth():
        return 1 / tanh(df)
    @implementation
    def coth():
        return (math.e**df + math.e**(-df)) / (math.e**df - math.e**(-df))

@macro
def sech(df: AnyDensity) -> Density:
    @implementation(since=113)
    def sech():
        return 2 / (math.e**df + math.e**(-df))

@macro
def csch(df: AnyDensity) -> Density:
    @implementation(since=113)
    def csch():
        return 2 / (math.e**df - math.e**(-df))

# ======// Inverse Hyperbolic Trigonometric Functions //=========================================//

@macro
def arsinh(df: AnyDensity) -> Density:
    @implementation(until=113)
    def arcsinh():
        return math.spline(df, _samples("asinh"))
    @implementation
    def arcsinh():
        return math.log(df + math.sqrt(df**2 + 1))
    
@macro
def arcosh(df: AnyDensity) -> Density:
    @implementation(since=113)
    def arccosh():
        if df >= 1:
            return math.log(df + math.sqrt(df**2 - 1))
        else:
            return math.NaN
        
@macro
def artanh(df: AnyDensity) -> Density:
    @implementation(since=113)
    def arctanh():
        if -1 < df < 1:
            return 0.5 * math.log((1+df) / (1-df))
        else:
            return math.NaN
        
@macro
def arcoth(df: AnyDensity) -> Density:
    @implementation(since=113)
    def arccoth():
        if df < -1 or df > 1:
            return 0.5 * math.log((1+df) / (1-df))
        else:
            return math.NaN
        
@macro
def arsech(df: AnyDensity) -> Density:
    @implementation(since=113)
    def arcsech():
        if 0 < df <= 1:
            return math.log(1/df + math.sqrt(1/df**2 - 1))
        else:
            return math.NaN
        
@macro
def arcsch(df: AnyDensity) -> Density:
    @implementation(since=113)
    def arccsch():
        if df != 0:
            return math.log(1/df + math.sqrt(1/df**2 + 1))
        else:
            return math.NaN
        

# ======// arctan2 //============================================================================//

@macro
def arctan2(df1: AnyDensity, df2: AnyDensity) -> Density:
    # Returns pi for x < 0 and y == 0
    # https://en.wikipedia.org/wiki/Atan2
    # We do not use half-angle formula to avoid precission loss with the atan definition
    if df1 > 0:
        return arctan(df2/df1)
    elif df1 < 0:
        if df2 > 0:
            return arctan(df2/df1) + pi
        elif df2 == 0:
            return pi
        else:
            return arctan(df2/df1) - pi
    else:
        if df2 > 0:
            return pi/2
        else:
            return - pi/2