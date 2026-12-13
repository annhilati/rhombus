from typing import Callable, Any

from rhombus.core.syntax import register_syntax_helpers, transform_ast

# TODO: Check whether we can parse on file-level
# TODO: Check whether we can implement a common abstraction for this kind of stuff

def _dsl_is_nan(val: Any) -> Any:
    import math
    if isinstance(val, (int, float)):
        return math.isnan(val)
    from rhombus.std.conditional.fluent import when
    return when(val).is_nan()

def _dsl_if_helper(cond: Any, true_func: Callable[[], Any], false_func: Callable[[], Any]) -> Any:
    # Resolve condition class dynamically to avoid circular imports
    from rhombus.std.conditional.fluent import Condition, Causality 
    if isinstance(cond, Condition):
        # We know it returns a Causality if we call .then()
        return cond.then(true_func()).otherwise(false_func())
    elif isinstance(cond, Causality):
        raise TypeError("Causality cannot be used as a condition")
    else:
        return true_func() if cond else false_func()

def _dsl_if_block_helper(cond: Any, true_fn: Callable[..., Any], false_fn: Callable[..., Any], *args):
    from rhombus.std.conditional.fluent import Condition, Causality
    if isinstance(cond, Condition):
        t_vals, t_has_ret, t_ret = true_fn(*args)
        f_vals, f_has_ret, f_ret = false_fn(*args)
        if t_has_ret and f_has_ret:
            # Both branches return, so we merge the return values
            return t_vals, True, cond.then(t_ret).otherwise(f_ret)
        elif t_has_ret or f_has_ret:
            # One branch returns but the other doesn't.
            # Since we evaluate both branches, we cannot magically skip the rest of the function.
            raise TypeError(
                "Inside of macros, early returns inside Density-dependent if-statements are not supported unless all branches including the 'else' branch return a value. "
                "Please structure your code so that either all branches return, or no do (and return at the end of the macro instead)."
            )

        merged_vars = []
        for t, f in zip(t_vals, f_vals):
            if t is f:
                merged_vars.append(t)
            else:
                merged_vars.append(cond.then(t).otherwise(f))
        merged_vars = tuple(merged_vars)
        
        return merged_vars, False, None
    elif isinstance(cond, Causality):
        raise TypeError("Causality cannot be used as a condition")
    else:
        if cond:
            vals, has_ret, ret = true_fn(*args)
        else:
            vals, has_ret, ret = false_fn(*args)
        return vals, has_ret, ret

def _dsl_and(a, b_fn):
    from rhombus.std.conditional.fluent import Condition
    if isinstance(a, Condition):
        return a & b_fn()
    return a and b_fn()

def _dsl_or(a, b_fn):
    from rhombus.std.conditional.fluent import Condition
    if isinstance(a, Condition):
        return a | b_fn()
    return a or b_fn()

def _dsl_not(a_fn):
    a = a_fn()
    from rhombus.std.conditional.fluent import Condition
    if isinstance(a, Condition):
        return ~a
    return not a

def _dsl_with_block_helper(context_manager, body_fn, *args):
    if hasattr(context_manager, "wrap_density"):
        # DSL mode
        vals, has_ret, ret = body_fn(*args)
        wrapped_vars = tuple(context_manager.wrap_density(v) if v is not None else None for v in vals)
        wrapped_ret = context_manager.wrap_density(ret) if has_ret else None
        return wrapped_vars, has_ret, wrapped_ret
    else:
        # Standard context manager (fallback for normal Python)
        with context_manager:
            return body_fn(*args)
        
CONDITIONAL_HELPERS = {
    "_dsl_is_nan": _dsl_is_nan,
    "_dsl_if_helper": _dsl_if_helper,
    "_dsl_if_block_helper": _dsl_if_block_helper,
    "_dsl_with_block_helper": _dsl_with_block_helper,
    "_dsl_and": _dsl_and,
    "_dsl_or": _dsl_or,
    "_dsl_not": _dsl_not,
}

register_syntax_helpers(CONDITIONAL_HELPERS)


def transform_conditional_ast(func: Callable) -> Callable:
    return transform_ast(func, helpers=CONDITIONAL_HELPERS)