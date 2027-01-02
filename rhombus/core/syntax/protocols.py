"""Protocols / mixins for types that participate in symbolic control flow."""

__all__ = ["SymbolicCondition", "SymbolicContext"]

from typing import Any, Callable


class SymbolicCondition:
    """Mixin/protocol for condition objects used in symbolic `if`/`elif`/`else` and boolean ops.
    
    ## Required Method Implementations
        **\\_\\_sym_if__** : *(Self, Any, Any) -> Any*
        Merges the values of two opposing conditional branches.
        
        **\\_\\_sym_and__** : *(Self, Callable) -> Any*
        Builds a condition composed of two parallel conditions.
        
        **\\_\\_sym_or__** : *(Self, Callable) -> Any*
        Builds a condition composed of two alternative conditions.
        
        **\\_\\_sym_not__** : *Self -> Any*
        Builds an inverted condition.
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

    ## Required Method Implementations
        **\\_\\_sym_wrap__** : *(Self, Any) -> Any*
        Handles values mutated or returned in the with-statement.
    """

    def __sym_wrap__(self, value: Any) -> Any:
        raise NotImplementedError(f"{type(self).__name__} must implement __sym_wrap__")
