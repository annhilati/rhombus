__all__ = [
    "CacheNodeContext",
    "CacheCondition",
    "insert_caches",
    "Conditions",
]

from typing import Any, Iterable, Callable
import dataclasses
import sys

from rhombus.core.data import DatapackNode, DensityFunction, Reference, constant
from rhombus.core.deferred import Deferred
from rhombus.engine.utils import (
    TRUE_CACHES,
    CACHE_LIKES,
    EXPENSIVE_NODES,
    DONT_CACHE_INSIDE,
    generate_identifier,
    unwrap_nested_references,
)
from rhombus.library.vanilla import density_function_types as dft
from rhombus.std.builtin.density import Density


# Datapack density functions can have exceptionally deep ASTs.
# We bump the recursion limit to prevent crashes during tree traversals and recursive hashing.
if sys.getrecursionlimit() < 10000:
    sys.setrecursionlimit(10000)


@dataclasses.dataclass(frozen=True)
class CacheNodeContext:
    """Precomputed per-node context passed to caching conditions."""

    effective_occurrences: int
    subtree_size: int
    has_expensive_node: bool


type CacheCondition = Callable[[DensityFunction, CacheNodeContext], bool]


def _compute_subtree_stats(root: DensityFunction) -> dict[int, tuple[int, bool]]:
    """Computes `(node_count, contains_expensive_node)` bottom-up in O(N) per unique node."""
    stats: dict[int, tuple[int, bool]] = {}

    def compute(value: Any) -> tuple[int, bool]:
        obj_id = id(value)
        if obj_id in stats:
            return stats[obj_id]

        if isinstance(value, DensityFunction):
            if isinstance(value, Reference):
                res = (0, False)
                stats[obj_id] = res
                return res

            total_size = 1
            exp_check = EXPENSIVE_NODES.get(type(value))
            has_expensive = bool(exp_check(value)) if exp_check is not None else False

            for child in value.fields.values():
                child_size, child_exp = compute(child)
                total_size += child_size
                has_expensive = has_expensive or child_exp

            res = (total_size, has_expensive)
            stats[obj_id] = res
            return res

        if isinstance(value, DatapackNode):
            # Traverse CodecStructs (e.g. SplineConfig, SplinePoint) without counting them as DensityFunction nodes
            total_size = 0
            has_expensive = False
            for child in value.fields.values():
                child_size, child_exp = compute(child)
                total_size += child_size
                has_expensive = has_expensive or child_exp
            res = (total_size, has_expensive)
            stats[obj_id] = res
            return res

        if isinstance(value, dict):
            total_size = 0
            has_expensive = False
            for k, v in value.items():
                ks, ke = compute(k)
                vs, ve = compute(v)
                total_size += ks + vs
                has_expensive = has_expensive or ke or ve
            stats[obj_id] = (total_size, has_expensive)
            return stats[obj_id]

        if isinstance(value, (list, tuple, set, frozenset)):
            total_size = 0
            has_expensive = False
            for item in value:
                s, e = compute(item)
                total_size += s
                has_expensive = has_expensive or e
            stats[obj_id] = (total_size, has_expensive)
            return stats[obj_id]

        return (0, False)

    compute(root)
    return stats


def _count_cacheable_occurrences(root: DatapackNode) -> dict[DatapackNode, int]:
    """Counts node occurrences outside cache-bypassing subtrees (configured via `DONT_CACHE_INSIDE`)."""
    counts: dict[DatapackNode, int] = {}

    def collect(value: Any) -> None:
        if isinstance(value, DatapackNode):
            counts[value] = counts.get(value, 0) + 1
            # Skip fields whose evaluation context bypasses caches so unreachable uses don't inflate counts
            no_cache_lookup = DONT_CACHE_INSIDE.get(type(value))
            blocked_fields = (
                no_cache_lookup(value)
                if no_cache_lookup is not None and isinstance(value, DensityFunction)
                else ()
            )
            for field_name, field_value in value.fields.items():
                if field_name not in blocked_fields:
                    collect(field_value)
        elif isinstance(value, (list, tuple, set, frozenset)):
            for item in value:
                collect(item)
        elif isinstance(value, dict):
            for k, v in value.items():
                collect(k)
                collect(v)

    collect(root)
    return counts


def insert_caches(
    root: DensityFunction,
    *conditions: CacheCondition,
    wrapper: Callable[[DensityFunction], DensityFunction] = dft.cache,
    unwrap_references: bool = True,
) -> tuple[DensityFunction, dict[DensityFunction, int]]:
    """Inserts cache wrappers around nodes matching all `conditions`, tracking deduplication and cache scopes."""
    occurrences = _count_cacheable_occurrences(root)
    subtree_stats = _compute_subtree_stats(root)
    replacement_info: dict[DensityFunction, int] = {}
    memo: dict[tuple[int, int, bool, bool], Any] = {}

    cacher_types = tuple(TRUE_CACHES)
    cache_like_types = tuple(CACHE_LIKES)

    def _should_cache(
        node: DensityFunction,
        saved_evals: int,
        skip_direct_cacher_input: bool,
        inside_no_cache: bool,
    ) -> bool:
        if inside_no_cache or skip_direct_cacher_input:
            return False
        if isinstance(node, (Reference, constant)) or isinstance(node, cacher_types + cache_like_types):
            return False

        # Subtract evaluations already deduplicated by ancestor caches along the current branch
        effective_occ = occurrences.get(node, 0) - saved_evals
        size, has_expensive = subtree_stats.get(id(node), (1, False))
        ctx = CacheNodeContext(
            effective_occurrences=effective_occ,
            subtree_size=size,
            has_expensive_node=has_expensive,
        )
        return all(cond(node, ctx) for cond in conditions)

    def visit(
        value: Any,
        saved_evals: int = 0,
        skip_direct_cacher_input: bool = False,
        inside_no_cache: bool = False,
    ) -> Any:
        memo_key = (id(value), saved_evals, skip_direct_cacher_input, inside_no_cache)
        if memo_key in memo:
            return memo[memo_key]

        if isinstance(value, DensityFunction):
            is_cacher = isinstance(value, cacher_types)
            should_cache = _should_cache(value, saved_evals, skip_direct_cacher_input, inside_no_cache)

            child_saved_evals = saved_evals
            if should_cache or is_cacher:
                # Caching this node removes (occ - 1) redundant evaluations for all descendant nodes
                child_saved_evals += max(0, occurrences.get(value, 0) - 1)

            # Only block caching in specific fields that switch to an isolated context (e.g. domain_warp.input),
            # keeping sibling fields evaluated in the outer context (e.g. offset_x/y/z) cacheable.
            no_cache_lookup = DONT_CACHE_INSIDE.get(type(value))
            no_cache_fields = no_cache_lookup(value) if no_cache_lookup is not None else ()

            current_fields = value.fields
            new_fields = {
                fn: visit(
                    fv,
                    child_saved_evals,
                    skip_direct_cacher_input=(is_cacher and fn == "input"),
                    inside_no_cache=(inside_no_cache or fn in no_cache_fields),
                )
                for fn, fv in current_fields.items()
            }
            if any(new_fields[fn] is not fv for fn, fv in current_fields.items()):
                transformed = dataclasses.replace(value, **new_fields)
            else:
                transformed = value

            if should_cache:
                replacement_info[value] = replacement_info.get(value, 0) + 1
                wrapped = wrapper(transformed)
                if unwrap_references:
                    wrapped = unwrap_nested_references(wrapped)
                if isinstance(wrapped, Reference):
                    res = wrapped
                else:
                    res = Reference(
                        generate_identifier(wrapped.serialize_toplevel()),
                        definition=wrapped,
                    )
            else:
                res = transformed

            memo[memo_key] = res
            return res

        if isinstance(value, DatapackNode):
            current_fields = value.fields
            new_fields = {
                fn: visit(fv, saved_evals, False, inside_no_cache)
                for fn, fv in current_fields.items()
            }
            if any(new_fields[fn] is not fv for fn, fv in current_fields.items()):
                res = dataclasses.replace(value, **new_fields)
            else:
                res = value
            memo[memo_key] = res
            return res

        if isinstance(value, dict):
            res = {
                visit(k, saved_evals, False, inside_no_cache): visit(v, saved_evals, False, inside_no_cache)
                for k, v in value.items()
            }
            memo[memo_key] = res
            return res

        if isinstance(value, (list, tuple, set, frozenset)):
            res = type(value)(
                [visit(item, saved_evals, False, inside_no_cache) for item in value]
            )
            memo[memo_key] = res
            return res

        memo[memo_key] = value
        return value

    return visit(root), replacement_info


class Conditions:
    """Composable O(1) predicates evaluated against `(node, CacheNodeContext)`."""

    @staticmethod
    def is_one_of(
        target_nodes: Iterable[Density | DatapackNode | Deferred[DensityFunction]],
    ) -> CacheCondition:
        """Applies if the node is one of the specified target nodes."""
        targets = []
        for n in target_nodes:
            if isinstance(n, (Density, Deferred)):
                targets.append(n.build())
            else:
                targets.append(n)

        def condition(node: DensityFunction, ctx: CacheNodeContext) -> bool:
            for target in targets:
                if isinstance(target, type) and isinstance(node, target):
                    return True
                if node == target:
                    return True
            return False

        return condition

    @staticmethod
    def occurrences_satisfy(validator: Callable[[int], bool]) -> CacheCondition:
        """Applies if the node's effective occurrence count satisfies `validator`."""
        def condition(node: DensityFunction, ctx: CacheNodeContext) -> bool:
            return validator(ctx.effective_occurrences)
        return condition

    @staticmethod
    def size_satisfies(validator: Callable[[int], bool]) -> CacheCondition:
        """Applies if the node's subtree size satisfies `validator`."""
        def condition(node: DensityFunction, ctx: CacheNodeContext) -> bool:
            return validator(ctx.subtree_size)
        return condition

    @staticmethod
    def is_expensive() -> CacheCondition:
        """Applies if the node or its subtree contains an expensive node."""
        def condition(node: DensityFunction, ctx: CacheNodeContext) -> bool:
            return ctx.has_expensive_node
        return condition

    @staticmethod
    def is_of_type(*types: type[DatapackNode]) -> CacheCondition:
        """Applies if the node is an instance of one of the specified types."""
        def condition(node: DensityFunction, ctx: CacheNodeContext) -> bool:
            return isinstance(node, types)
        return condition

    @staticmethod
    def all_of(*conditions: CacheCondition) -> CacheCondition:
        """Applies if all given conditions match."""
        def condition(node: DensityFunction, ctx: CacheNodeContext) -> bool:
            return all(cond(node, ctx) for cond in conditions)
        return condition

    @staticmethod
    def any_of(*conditions: CacheCondition) -> CacheCondition:
        """Applies if at least one of the given conditions matches."""
        def condition(node: DensityFunction, ctx: CacheNodeContext) -> bool:
            return any(cond(node, ctx) for cond in conditions)
        return condition