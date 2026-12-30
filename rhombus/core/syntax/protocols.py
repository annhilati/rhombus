"""Protocols / mixins for types that participate in symbolic control flow."""

__all__ = ["SymbolicCondition", "SymbolicContext"]

from typing import Any, Callable


class SymbolicCondition:
    """Mixin/protocol for condition objects used in symbolic `if`/`elif`/`else` and boolean ops.

    Subclasses implement `__sym_if__`, `__sym_and__`, `__sym_or__`, and `__sym_not__`
    to define how branches and boolean combinations are merged without Python short-circuiting.
    """

    def __sym_if__(self, true_val: Any, false_val: Any) -> Any:
        raise NotImplementedError(f"{type(self).__name__} must implement __sym_if__")

    def __sym_and__(self, other_fn: Callable[[], Any]) -> Any:
        raise NotImplementedError(f"{type(self).__name__} must implement __sym_and__")

    def __sym_or__(self, other_fn: Callable[[], Any]) -> Any:
        raise NotImplementedError(f"{type(self).__name__} must implement __sym_or__")

    def __sym_not__(self) -> Any:
        raise NotImplementedError(f"{type(self).__name__} must implement __sym_not__")


class SymbolicContext:
    """Mixin/protocol for context managers used in symbolic `with` blocks.

    Subclasses implement `__sym_wrap__` to transform variables assigned or returned
    within the `with` block.
    """

    def __sym_wrap__(self, value: Any) -> Any:
        raise NotImplementedError(f"{type(self).__name__} must implement __sym_wrap__")
