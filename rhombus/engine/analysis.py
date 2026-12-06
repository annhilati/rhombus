__all__ = [
    "count_node_values",
    "analyze_complexity",
    "DensityFunctionComplexityInfo",
    "DensityFunctionStats",
    "DatapackResourceStats",
    "ResourceTypeStats",
    "NodeGroupStats",
]

from typing import Any
import dataclasses

from rhombus.core.node import DatapackNode, walk
from rhombus.core.models import DensityFunction, Reference, DatapackResource, CodecStruct
from rhombus.engine.utils import TRUE_CACHERS, IDENTIFIER_PREAMBLE


@dataclasses.dataclass
class DensityFunctionStats:
    effective: int = 0
    total: int = 0
    effective_counts: dict[type[DensityFunction], int] = dataclasses.field(default_factory=dict)
    total_counts: dict[type[DensityFunction], int] = dataclasses.field(default_factory=dict)
    defined_references: int = 0
    defined_reference_uses: int = 0
    unknown_references: int = 0
    unknown_reference_uses: int = 0


@dataclasses.dataclass
class ResourceTypeStats:
    unique_definitions: int = 0
    effective_uses: int = 0
    total_uses: int = 0
    unique_unknown_references: int = 0
    unknown_reference_uses: int = 0


@dataclasses.dataclass
class DatapackResourceStats:
    unique_definitions: int = 0
    effective_uses: int = 0
    total_uses: int = 0
    unique_unknown_references: int = 0
    unknown_reference_uses: int = 0
    types: dict[type[DatapackResource], ResourceTypeStats] = dataclasses.field(default_factory=dict)


@dataclasses.dataclass
class NodeGroupStats[T: DatapackNode]:
    total: int = 0
    counts: dict[type[T], int] = dataclasses.field(default_factory=dict)


@dataclasses.dataclass
class DensityFunctionComplexityInfo:
    density_functions: DensityFunctionStats = dataclasses.field(default_factory=DensityFunctionStats)
    datapack_resources: DatapackResourceStats = dataclasses.field(default_factory=DatapackResourceStats)
    codec_structs: NodeGroupStats[CodecStruct] = dataclasses.field(default_factory=NodeGroupStats)
    other: NodeGroupStats[DatapackNode] = dataclasses.field(default_factory=NodeGroupStats)


def count_node_values(node: DatapackNode) -> dict[DatapackNode, int]:
    """Recursively count unique nodes.

    Nodes that are equal are grouped.
    """

    if not isinstance(node, DatapackNode):
        raise TypeError("Expected RhombusASTNode instance")

    counts: dict[DatapackNode, int] = {}
    for n in walk(node):
        counts[n] = counts.get(n, 0) + 1

    return counts


def analyze_complexity(node: DensityFunction) -> DensityFunctionComplexityInfo:
    if not isinstance(node, DensityFunction):
        raise TypeError("Expected DensityFunction instance")

    out = DensityFunctionComplexityInfo()
    visited_df_references: set[str] = set()
    visited_cached_dfs: set[DensityFunction] = set()
    visited_resources: set[DatapackResource] = set()
    visited_resource_refs: set[str] = set()

    def increment_type(target: dict[type[Any], int], obj: DatapackNode) -> None:
        node_type = type(obj)
        target[node_type] = target.get(node_type, 0) + 1

    def visit(
        value: DatapackNode | Any,
        we_are_in_cached: bool = False,
        parent_already_cached: bool = False,
        active_refs: frozenset[str] = frozenset(),
    ) -> None:
        
        if isinstance(value, DensityFunction):
            if isinstance(value, Reference):
                
                if value.definition is not None:
                    out.density_functions.defined_reference_uses += 1
                    if value.identifier not in visited_df_references:
                        visited_df_references.add(value.identifier)
                        out.density_functions.defined_references += 1
                    if value.identifier not in active_refs:
                        visit(
                            value.definition,
                            we_are_in_cached=we_are_in_cached,
                            parent_already_cached=parent_already_cached,
                            active_refs=active_refs | {value.identifier},
                        )
                    return

                out.density_functions.unknown_reference_uses += 1
                if value.identifier not in visited_df_references:
                    visited_df_references.add(value.identifier)
                    out.density_functions.unknown_references += 1
                return

            out.density_functions.total += 1
            increment_type(out.density_functions.total_counts, value)

            already_counted = parent_already_cached or (we_are_in_cached and value in visited_cached_dfs)
            if not already_counted:
                if we_are_in_cached:
                    visited_cached_dfs.add(value)
                out.density_functions.effective += 1
                increment_type(out.density_functions.effective_counts, value)

            if isinstance(value, tuple(TRUE_CACHERS)):
                we_are_in_cached = True

            for child_node in value.fields.values():
                visit(
                    child_node,
                    we_are_in_cached=we_are_in_cached,
                    parent_already_cached=already_counted,
                    active_refs=active_refs,
                )

        elif isinstance(value, DatapackResource):
            res_type = type(value)
            type_stats = out.datapack_resources.types.setdefault(res_type, ResourceTypeStats())

            if value.is_reference:
                out.datapack_resources.unknown_reference_uses += 1
                type_stats.unknown_reference_uses += 1
                if value.identifier not in visited_resource_refs:
                    visited_resource_refs.add(value.identifier)
                    out.datapack_resources.unique_unknown_references += 1
                    type_stats.unique_unknown_references += 1
                return

            out.datapack_resources.total_uses += 1
            type_stats.total_uses += 1
            if not parent_already_cached:
                out.datapack_resources.effective_uses += 1
                type_stats.effective_uses += 1

            if value not in visited_resources:
                visited_resources.add(value)
                out.datapack_resources.unique_definitions += 1
                type_stats.unique_definitions += 1
                for child_node in value.fields.values():
                    visit(
                        child_node,
                        we_are_in_cached=we_are_in_cached,
                        parent_already_cached=parent_already_cached,
                        active_refs=active_refs,
                    )

        elif isinstance(value, CodecStruct):
            out.codec_structs.total += 1
            increment_type(out.codec_structs.counts, value)
            for child_node in value.fields.values():
                visit(child_node, we_are_in_cached=we_are_in_cached, parent_already_cached=parent_already_cached, active_refs=active_refs)

        elif isinstance(value, DatapackNode):
            out.other.total += 1
            increment_type(out.other.counts, value)
            for child_node in value.fields.values():
                visit(child_node, we_are_in_cached=we_are_in_cached, parent_already_cached=parent_already_cached, active_refs=active_refs)

        elif isinstance(value, dict):
            for item in value.keys():
                visit(item, we_are_in_cached, parent_already_cached, active_refs)
            for item in value.values():
                visit(item, we_are_in_cached, parent_already_cached, active_refs)

        elif isinstance(value, (list, tuple, set, frozenset)):
            for item in value:
                visit(item, we_are_in_cached, parent_already_cached, active_refs)

    root = node
    while isinstance(root, Reference) and root.identifier.startswith(IDENTIFIER_PREAMBLE) and root.definition is not None:
        root = root.definition

    visit(root, we_are_in_cached=False)

    return out
