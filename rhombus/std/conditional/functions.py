__all__ = ["range_choice", "interval_select", "half_negative", "quarter_negative"]

from rhombus.std.builtin.density import Density, AnyDensity
from rhombus.std.builtin.macros import macro, implementation
from rhombus.library.vanilla import density_function_types as dft


@macro
def range_choice(
    input: AnyDensity,
    min_inclusive: float,
    max_exclusive: float,
    when_in_range: AnyDensity,
    when_out_of_range: AnyDensity,
) -> Density:
    """Computes the input value, and depending on that result returns one of two other density functions.
    
    `range_choice` can be used like if-else-statements, but to build large conditionality trees use Pythons `if / elif / else` keywords instead.    
    ```
    if input >= min_inclucive:
        if input < max_exclusive:
            return when_in_range
    return when_out_of_range
    ```

    ---
    [Minecraft Wiki Reference](https://minecraft.wiki/w/Density_function#range_choice)
    """
    return dft.range_choice(
        input=input.build(),
        min_inclusive=min_inclusive,
        max_exclusive=max_exclusive,
        when_in_range=when_in_range.build(),
        when_out_of_range=when_out_of_range.build(),
    )


@macro
def interval_select(
    input: AnyDensity, thresholds: list[float], functions: list[AnyDensity]
) -> Density:
    """Selects between a number of density functions based on an input density function and a set of threshold values.

    Parameters:
        input (density function): Density Function, to be compared with given thresholds.
        thresholds (list[float]):  Threshold values to compare input with. Must be non-empty.
            If `input < thresholds[i]`, `functions[i]` will be selected. If the input is greater than the last threshold value, the last function will be selected.
            Must be one fewer thresholds than functions.
        functions (list[density function]): List of density functions to be selected from. Must be one more element in functions than in thresholds.

    ---
    [Minecraft Wiki Reference](https://minecraft.wiki/w/Density_function#interval_select)
    """
    @implementation(until=104.0)
    # we primarily have this legacy implementation here to simplify building conditional trees with the interfaces from ~.fluent
    def backwards_compat():
        result = functions[-1].build()
        for i in range(len(thresholds) - 1, -1, -1):
            result = dft.range_choice(input.build(), -dft.literal_number_limit, thresholds[i], functions[i].build(), result)
        return result

    @implementation()
    def interval_select():
        return dft.interval_select(
            input.build(), thresholds, [function.build() for function in functions]
        )

@macro
def half_negative(input: AnyDensity):
    """Returns half of the input if it is negative and the input itself otherwise."""
    return Density(dft.half_negative(input.build()))

@macro
def quarter_negative(input: AnyDensity):
    """Returns a quarter of the input if it is negative and the input itself otherwise."""
    return Density(dft.quarter_negative(input.build()))