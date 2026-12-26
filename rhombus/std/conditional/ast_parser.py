from typing import Callable, Any

from rhombus.core.syntax import register_syntax_helpers, transform_ast

# TODO: Check whether we can implement a common abstraction for this kind of stuff

def _dsl_is_nan(val: Any) -> Any:
    __tracebackhide__ = True
    import math
    if isinstance(val, (int, float)):
        return math.isnan(val)
    from rhombus.std.conditional.fluent import when
    return when(val).is_nan()

def _dsl_if_helper(cond: Any, true_func: Callable[[], Any], false_func: Callable[[], Any]) -> Any:
    __tracebackhide__ = True
    # Resolve condition class dynamically to avoid circular imports
    from rhombus.std.conditional.fluent import Condition, Causality 
    if isinstance(cond, Condition):
        # We know it returns a Causality if we call .then()
        return cond.then(true_func()).otherwise(false_func())
    elif isinstance(cond, Causality):
        raise TypeError("Causality cannot be used as a condition")
    else:
        return true_func() if cond else false_func()

def _dsl_if_block_helper(
    cond: Any,
    true_fn: Callable[..., Any],
    false_fn: Callable[..., Any],
    *args,
    _dsl_has_mutation: bool = False,
):
    __tracebackhide__ = True
    from rhombus.std.conditional.fluent import Condition, Causality
    if isinstance(cond, Condition):
        if _dsl_has_mutation:
            raise TypeError(
                "In-place attribute or subscript assignments inside a Condition-dependent 'if' statement are not supported."
            )
        t_vals, t_flow, t_ret = true_fn(*args)
        f_vals, f_flow, f_ret = false_fn(*args)
        if t_flow in ("break", "continue") or f_flow in ("break", "continue"):
            raise TypeError(
                "'break' and 'continue' inside Condition-dependent 'if' statements are not supported."
            )
        if t_flow == "return" and f_flow == "return":
            # Both branches return, so we merge the return values
            return t_vals, "return", cond.then(t_ret).otherwise(f_ret)
        elif t_flow == "return" or f_flow == "return":
            # One branch returns but the other doesn't.
            # Since we evaluate both branches, we cannot magically skip the rest of the function.
            raise TypeError(
                "Inside of macros, early returns inside Density-dependent if-statements are not supported unless all branches including the 'else' branch return a value. "
                "Please structure your code so that either all branches return, or no do (and return at the end of the macro instead)."
            )

        merged_vars = []
        import types
        for t, f in zip(t_vals, f_vals):
            if t is f:
                merged_vars.append(t)
            elif isinstance(t, (types.FunctionType, type, types.ModuleType)) or isinstance(f, (types.FunctionType, type, types.ModuleType)):
                raise TypeError(
                    "Defining functions, classes, or importing modules inside a Condition-dependent 'if' statement is not supported."
                )
            elif t is None or f is None:
                raise TypeError(
                    "Variables assigned inside a Condition-dependent 'if' statement must either be initialized beforehand or assigned in all branches (including 'else')."
                )
            else:
                merged_vars.append(cond.then(t).otherwise(f))
        merged_vars = tuple(merged_vars)
        
        return merged_vars, None, None
    elif isinstance(cond, Causality):
        raise TypeError("Causality cannot be used as a condition")
    else:
        if cond:
            vals, flow, ret = true_fn(*args)
        else:
            vals, flow, ret = false_fn(*args)
        return vals, flow, ret

def _dsl_chain(left, *steps):
    """Evaluate adjacent comparisons in order, keeping the last result intact."""
    __tracebackhide__ = True
    from rhombus.std.conditional.fluent import Condition
    pending = None
    for index, (operand, compare) in enumerate(steps):
        right = operand()
        result = compare(left, right)
        if index == len(steps) - 1:
            return result if pending is None else _dsl_and(pending, lambda value=result: value)
        if isinstance(result, Condition):
            pending = result if pending is None else pending & result
        elif not result:
            return result if pending is None else False
        left = right

def _dsl_and(a, b_fn):
    __tracebackhide__ = True
    from rhombus.std.conditional.fluent import Condition
    if isinstance(a, Condition):
        b = b_fn()
        if isinstance(b, Condition):
            return a & b
        return a if b else False
    return a and b_fn()

def _dsl_or(a, b_fn):
    __tracebackhide__ = True
    from rhombus.std.conditional.fluent import Condition
    if isinstance(a, Condition):
        b = b_fn()
        if isinstance(b, Condition):
            return a | b
        return True if b else a
    return a or b_fn()

def _dsl_not(a):
    __tracebackhide__ = True
    from rhombus.std.conditional.fluent import Condition
    if isinstance(a, Condition):
        return ~a
    return not a

def _dsl_with_block_helper(context_manager, body_fn, *args):
    __tracebackhide__ = True
    if hasattr(context_manager, "wrap_density"):
        # DSL mode
        vals, flow, ret = body_fn(*args)
        wrapped_vars = tuple(context_manager.wrap_density(v) if v is not None else None for v in vals)
        wrapped_ret = context_manager.wrap_density(ret) if flow == "return" else None
        return wrapped_vars, flow, wrapped_ret
    else:
        # Standard context manager (fallback for normal Python)
        with context_manager:
            return body_fn(*args)
        return args, None, None
        
CONDITIONAL_HELPERS = {
    "_dsl_is_nan": _dsl_is_nan,
    "_dsl_if_helper": _dsl_if_helper,
    "_dsl_if_block_helper": _dsl_if_block_helper,
    "_dsl_with_block_helper": _dsl_with_block_helper,
    "_dsl_chain": _dsl_chain,
    "_dsl_and": _dsl_and,
    "_dsl_or": _dsl_or,
    "_dsl_not": _dsl_not,
}

register_syntax_helpers(CONDITIONAL_HELPERS)


def transform_conditional_ast(func: Callable) -> Callable:
    return transform_ast(func, helpers=CONDITIONAL_HELPERS)
