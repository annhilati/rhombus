__all__ = ["transform_density_tree", "optimize_density_function", "Conditions"]

from typing import Any, Iterable, Callable
import dataclasses
import sys

from rhombus.core.models import DatapackNode, DensityFunction, Reference, constant, walk
from rhombus.core.deferred import Deferred
from rhombus.engine.analysis import count_node_values
from rhombus.engine.utils import (
    TRUE_CACHES,
    CACHE_LIKES,
    EXPENSIVE_NODES,
    DONT_CACHE_INSIDE,
    generate_identifier,
    unwrap_nested_references,
)
from rhombus.library.vanilla import types as vt
from rhombus.std.builtin.density import Density

# TODO: Add controll of when to partition in newer versions and how to wrap

# Datapack density functions can have exceptionally deep ASTs.
# We bump the recursion limit to prevent crashes during tree traversals and recursive hashing.
if sys.getrecursionlimit() < 10000:
    sys.setrecursionlimit(10000)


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


def transform_density_tree(
    root: DensityFunction,
    *conditions: Callable[[DensityFunction, dict[DatapackNode, int]], bool],
    transformer: Callable[[DensityFunction], DensityFunction],
) -> tuple[DensityFunction, dict[DensityFunction, int]]:
    """Generic conditional AST transformer with memoization and cache-scope tracking."""
    occurrences = count_node_values(root)
    replacement_info: dict[DensityFunction, int] = {}
    memo: dict[tuple[int, frozenset], Any] = {}

    def visit_and_replace_if_needed(
        value: DensityFunction | Any,
        nodes_being_cached: frozenset[DensityFunction] = frozenset(),
    ) -> DensityFunction | Any:
        memo_key = (id(value), nodes_being_cached)
        if memo_key in memo:
            return memo[memo_key]

        if isinstance(value, DensityFunction):
            cacher_types = tuple(TRUE_CACHES)
            is_inline_cacher = isinstance(value, cacher_types)
            is_already_cached_ref = isinstance(value, Reference) and isinstance(
                value.definition, cacher_types
            )

            new_nodes_being_cached = nodes_being_cached
            should_cache = (
                not is_inline_cacher
                and not is_already_cached_ref
                and value not in nodes_being_cached
                and all(cond(value, occurrences) for cond in conditions)
            )

            if should_cache:
                new_nodes_being_cached = nodes_being_cached | frozenset([value])
            elif is_inline_cacher and hasattr(value, "input"):
                new_nodes_being_cached = nodes_being_cached | frozenset([value.input])
            elif is_already_cached_ref and hasattr(value.definition, "input"):
                new_nodes_being_cached = nodes_being_cached | frozenset([value.definition.input])

            # Recursively transform children
            current_fields = value.fields
            new_fields = {
                field_name: visit_and_replace_if_needed(field_value, new_nodes_being_cached)
                for field_name, field_value in current_fields.items()
            }
            if any(new_fields[fn] is not fv for fn, fv in current_fields.items()):
                transformed_value = dataclasses.replace(value, **new_fields)
            else:
                transformed_value = value

            if should_cache:
                replacement_info[value] = replacement_info.get(value, 0) + 1
                res = transformer(transformed_value)
            else:
                res = transformed_value

            memo[memo_key] = res
            return res

        # If the value is a standard Python collection, we simply traverse the elements recursively.
        elif isinstance(value, dict):
            res = {
                visit_and_replace_if_needed(
                    k, nodes_being_cached
                ): visit_and_replace_if_needed(v, nodes_being_cached)
                for k, v in value.items()
            }
            memo[memo_key] = res
            return res

        elif isinstance(value, (list, tuple, set, frozenset)):
            res = type(value)(
                [
                    visit_and_replace_if_needed(item, nodes_being_cached)
                    for item in value
                ]
            )
            memo[memo_key] = res
            return res

        memo[memo_key] = value
        return value

    return visit_and_replace_if_needed(root), replacement_info


def _count_cacheable_occurrences(root: DatapackNode) -> dict[DatapackNode, int]:
    """Counts node occurrences outside cache-bypassing subtrees (configured via `DONT_CACHE_INSIDE`)."""
    counts: dict[DatapackNode, int] = {}

    def collect(value: Any) -> None:
        if isinstance(value, DatapackNode):
            counts[value] = counts.get(value, 0) + 1
            # Skip fields whose evaluation context bypasses caches so unreachable uses don't inflate counts
            no_cache_lookup = DONT_CACHE_INSIDE.get(type(value))
            blocked_fields = no_cache_lookup(value) if no_cache_lookup is not None and isinstance(value, DensityFunction) else ()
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


def optimize_density_function(
    root: DensityFunction,
    *,
    min_size: int = 12,
    min_occurrences: int = 2,
) -> tuple[DensityFunction, dict[DensityFunction, int]]:
    """Optimizes a `DensityFunction` AST by automatically caching recurring expensive or large subtrees."""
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
        if effective_occ < min_occurrences:
            return False
        size, has_expensive = subtree_stats.get(id(node), (1, False))
        return has_expensive or size >= min_size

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
                optimized = dataclasses.replace(value, **new_fields)
            else:
                optimized = value

            if should_cache:
                replacement_info[value] = replacement_info.get(value, 0) + 1
                wrapped = unwrap_nested_references(vt.cache(optimized))
                res = Reference(
                    generate_identifier(wrapped.serialize_toplevel()),
                    definition=wrapped,
                )
            else:
                res = optimized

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

    @staticmethod
    def is_one_of(
        target_nodes: Iterable[Density | DatapackNode | Deferred[DensityFunction]],
    ) -> Callable[[DensityFunction, dict[DatapackNode, int]], bool]:
        """Applies if the node is one of the specified target nodes."""
        targets = []
        for n in target_nodes:
            if isinstance(n, Density):
                targets.append(n.build())
            elif isinstance(n, Deferred):
                targets.append(n.build())
            else:
                targets.append(n)

        def condition(node: DensityFunction, occurrences: dict[DatapackNode, int]) -> bool:
            for target in targets:
                if isinstance(target, type) and isinstance(node, target):
                    return True
                if node == target:
                    return True
            return False

        return condition

    @staticmethod
    def occurrences_satisfy(validator: Callable[[int], bool]) -> Callable[[DensityFunction, dict[DatapackNode, int]], bool]:
        """Applies if the node occurs at least a specified number of times."""
        def condition(node: DensityFunction, occurrences: dict[DatapackNode, int]) -> bool:
            return validator(occurrences.get(node, 0))
        return condition

    @staticmethod
    def size_satisfies(validator: Callable[[int], bool]) -> Callable[[DensityFunction, dict[DatapackNode, int]], bool]:
        """Applies if the node has at least a specified number of toplevel nodes."""
        def condition(node: DensityFunction, occurrences: dict[DatapackNode, int]) -> bool:
            count = sum(1 for sub in walk(node) if isinstance(sub, DensityFunction) and not isinstance(sub, Reference))
            return validator(count)
        return condition

    @staticmethod
    def is_of_type(*types: type[DatapackNode]) -> Callable[[DensityFunction, dict[DatapackNode, int]], bool]:
        """Applies if the node is of one of specified types."""
        def condition(node: DensityFunction, occurrences: dict[DatapackNode, int]) -> bool:
            return isinstance(node, types)
        return condition
