"""Runtime dispatcher for rewritten symbolic control-flow constructs."""

__all__ = ["RUNTIME_SYMBOL", "SymbolicRuntime", "DEFAULT_RUNTIME"]

from typing import Any, Callable
import math
import types

from rhombus.core.syntax.protocols import SymbolicCondition, SymbolicContext

RUNTIME_SYMBOL = "__sym_rt__"


class SymbolicRuntime:
    """Dispatches rewritten control-flow operations to `SymbolicCondition`/`SymbolicContext` or standard Python."""

    def is_nan(self, val: Any) -> Any:
        __tracebackhide__ = True
        if hasattr(val, "__sym_is_nan__"):
            return val.__sym_is_nan__()
        return math.isnan(val)

    def if_expr(self, cond: Any, true_fn: Callable[[], Any], false_fn: Callable[[], Any]) -> Any:
        __tracebackhide__ = True
        if isinstance(cond, SymbolicCondition):
            return cond.__sym_if__(true_fn(), false_fn())
        return true_fn() if cond else false_fn()

    def if_block(
        self,
        cond: Any,
        true_fn: Callable[..., Any],
        false_fn: Callable[..., Any],
        *args: Any,
        has_mutation: bool = False,
        cont_fn: Callable[..., Any] | None = None,
    ) -> tuple[tuple[Any, ...], str | None, Any]:
        __tracebackhide__ = True
        if isinstance(cond, SymbolicCondition):
            if hasattr(cond, "__sym_if_block__"):
                return cond.__sym_if_block__(
                    true_fn,
                    false_fn,
                    *args,
                    has_mutation=has_mutation,
                    cont_fn=cont_fn,
                )
            if has_mutation:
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
                return t_vals, "return", cond.__sym_if__(t_ret, f_ret)

            if t_flow == "return" or f_flow == "return":
                if cont_fn is not None:
                    non_returning_vals = f_vals if t_flow == "return" else t_vals
                    c_vals, c_flow, c_ret = cont_fn(*non_returning_vals)
                    if c_flow == "return":
                        merged_ret = (
                            cond.__sym_if__(t_ret, c_ret)
                            if t_flow == "return"
                            else cond.__sym_if__(c_ret, f_ret)
                        )
                        return c_vals, "return", merged_ret

                raise TypeError(
                    "Early returns inside Condition-dependent if-statements require all branches (including any following continuation) to return a value."
                )

            merged_vars = []
            for t, f in zip(t_vals, f_vals):
                if t is f:
                    merged_vars.append(t)
                elif isinstance(t, (types.FunctionType, type, types.ModuleType)) or isinstance(
                    f, (types.FunctionType, type, types.ModuleType)
                ):
                    raise TypeError(
                        "Defining functions, classes, or importing modules inside a Condition-dependent 'if' statement is not supported."
                    )
                elif t is None or f is None:
                    raise TypeError(
                        "Variables assigned inside a Condition-dependent 'if' statement must either be initialized beforehand or assigned in all branches (including 'else')."
                    )
                else:
                    merged_vars.append(cond.__sym_if__(t, f))

            merged_tuple = tuple(merged_vars)
            if cont_fn is not None:
                return cont_fn(*merged_tuple)
            return merged_tuple, None, None

        vals, flow, ret = true_fn(*args) if cond else false_fn(*args)
        if flow is not None:
            return vals, flow, ret
        if cont_fn is not None:
            return cont_fn(*vals)
        return vals, flow, ret

    def bool_and(self, a: Any, b_fn: Callable[[], Any]) -> Any:
        __tracebackhide__ = True
        if isinstance(a, SymbolicCondition):
            return a.__sym_and__(b_fn)
        return a and b_fn()

    def bool_or(self, a: Any, b_fn: Callable[[], Any]) -> Any:
        __tracebackhide__ = True
        if isinstance(a, SymbolicCondition):
            return a.__sym_or__(b_fn)
        return a or b_fn()

    def bool_not(self, a_fn: Callable[[], Any]) -> Any:
        __tracebackhide__ = True
        a = a_fn()
        if isinstance(a, SymbolicCondition):
            return a.__sym_not__()
        return not a

    def with_block(
        self,
        context_manager: Any,
        body_fn: Callable[..., Any],
        *args: Any,
    ) -> tuple[tuple[Any, ...], bool, Any]:
        __tracebackhide__ = True
        if isinstance(context_manager, SymbolicContext):
            vals, has_ret, ret = body_fn(*args)
            wrapped_vars = tuple(
                context_manager.__sym_wrap__(v) if v is not None else None for v in vals
            )
            wrapped_ret = context_manager.__sym_wrap__(ret) if has_ret else None
            return wrapped_vars, has_ret, wrapped_ret

        with context_manager:
            return body_fn(*args)
        return args, False, None


DEFAULT_RUNTIME = SymbolicRuntime()
