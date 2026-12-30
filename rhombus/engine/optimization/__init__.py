__all__ = [
    "optimize_density_function",
    "CacheNodeContext",
    "CacheCondition",
    "insert_caches",
    "Conditions",
]

from typing import Callable

from rhombus.core.data import DensityFunction
from rhombus.library.vanilla import types as vt
from rhombus.engine.optimization.cache_insertion import (
    CacheNodeContext, # re-export
    CacheCondition, # re-export
    insert_caches, # re-export
    Conditions, # re-export
)


def optimize_density_function(
    root: DensityFunction,
    *,
    cache: bool = True,
    cacher: Callable[[DensityFunction], DensityFunction] = vt.cache,
    cache_eligible_size: int = 12,
    fold_constants: bool = NotImplemented,
    algebraic_reassociation: bool = NotImplemented,
    eliminate_dead_code: bool = NotImplemented,
    # min_occurrences: int = 2,
) -> DensityFunction:
    """Optimizes a `DensityFunction` AST."""
    working = root
    if cache:
        working = insert_caches(
            working,
            Conditions.occurrences_satisfy(lambda n: n >= 2),
            Conditions.any_of(
                Conditions.is_expensive(),
                Conditions.size_satisfies(lambda n: n >= cache_eligible_size),
            ),
            wrapper=cacher,
        )[0]
    if fold_constants is not NotImplemented and fold_constants:
        raise NotImplementedError("Constant folding is not implemented yet")
    if algebraic_reassociation is not NotImplemented and algebraic_reassociation:
            raise NotImplementedError("Algebraic Reassociation is not implemented yet")
    if eliminate_dead_code is not NotImplemented and eliminate_dead_code:
        raise NotImplementedError("Dead code elimination is not implemented yet")
    return working
