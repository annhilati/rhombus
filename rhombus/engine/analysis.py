__all__ = [
    "count_node_values",
    "analyze_complexity",
    "DensityFunctionComplexityInfo",
]

from collections import Counter
import dataclasses

from rhombus.core.node import DatapackNode, _postorder
from rhombus.core.models import DensityFunction, Reference, DatapackResource, CodecStruct
from rhombus.engine.utils import TRUE_CACHES, DONT_CACHE_INSIDE, IDENTIFIER_PREAMBLE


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


def _count_occurrences(root: DatapackNode, *, cacheable_only: bool) -> dict[DatapackNode, int]:
    # Parents must contribute all paths before a child propagates its multiplicity.
    # Only the result is grouped by value. Equal but distinct nodes have their own edges.
    paths = Counter({id(root): 1})
    graph = list(_postorder(root))
    for node, edges in reversed(graph):
        uses = paths[id(node)]
        if not uses:
            continue
        bypass = DONT_CACHE_INSIDE.get(type(node)) if cacheable_only else None
        blocked = bypass(node) if bypass else ()
        for name, child in edges:
            if name not in blocked:
                paths[id(child)] += uses
    # Hash children first so parent hashes reuse the children's cached hashes.
    counts: Counter[DatapackNode] = Counter()
    for node, _ in graph:
        if uses := paths[id(node)]:
            counts[node] += uses
    return dict(counts)


def count_node_values(node: DatapackNode) -> dict[DatapackNode, int]:
    """Count all occurrences of each node value, including repeated uses of shared objects."""
    if not isinstance(node, DatapackNode):
        raise TypeError("Expected DatapackNode instance")
    return _count_occurrences(node, cacheable_only=False)


def analyze_complexity(node: DensityFunction) -> DensityFunctionComplexityInfo:
    """Estimate evaluations, counting one input evaluation per shared cache.

    A cache saves work across repeated uses of its output. Repeated children
    inside its input still execute on a cache miss. Domain-warped inputs
    bypass caches, so their evaluations are tracked separately.
    """
    if not isinstance(node, DensityFunction):
        raise TypeError("Expected DensityFunction instance")

    root = node
    while isinstance(root, Reference) and root.identifier.startswith(IDENTIFIER_PREAMBLE) and root.definition is not None:
        root = root.definition

    out = DensityFunctionComplexityInfo()
    dfs = out.density_functions
    resources = out.datapack_resources
    defined: set[str] = set()
    unknown: set[str] = set()
    visited_caches: set[DensityFunction] = set()
    visited_resources: set[DatapackResource] = set()
    unknown_resources: set[tuple[type, str]] = set()
    cache_types = tuple(TRUE_CACHES)
    totals = Counter({id(root): 1})
    normal = Counter({id(root): 1})
    bypassed: Counter[int] = Counter()

    for value, edges in reversed(list(_postorder(root))):
        key = id(value)
        total = totals[key]
        if not total:
            continue
        regular, isolated = normal[key], bypassed[key]
        effective = regular + isolated
        cls = type(value)

        if isinstance(value, Reference):
            if value.definition is None:
                unknown.add(value.identifier)
                dfs.unknown_reference_uses += total
            else:
                defined.add(value.identifier)
                dfs.defined_reference_uses += total
        elif isinstance(value, DensityFunction):
            dfs.total += total
            dfs.total_counts[cls] = dfs.total_counts.get(cls, 0) + total
            if effective:
                dfs.effective += effective
                dfs.effective_counts[cls] = dfs.effective_counts.get(cls, 0) + effective
            if regular and isinstance(value, cache_types):
                regular = int(value not in visited_caches)
                visited_caches.add(value)
        elif isinstance(value, DatapackResource):
            stats = resources.types.setdefault(cls, ResourceTypeStats())
            if value.is_reference:
                resources.unknown_reference_uses += total
                stats.unknown_reference_uses += total
                ref = (cls, value.identifier)
                if ref not in unknown_resources:
                    unknown_resources.add(ref)
                    resources.unique_unknown_references += 1
                    stats.unique_unknown_references += 1
                continue
            resources.total_uses += total
            stats.total_uses += total
            resources.effective_uses += effective
            stats.effective_uses += effective
            if value in visited_resources:
                continue
            visited_resources.add(value)
            resources.unique_definitions += 1
            stats.unique_definitions += 1
            # The definition lives in its own file regardless of how often it is used.
            total = 1
            regular = min(regular, 1)
            isolated = int(effective > 0 and not regular)
        else:
            group = out.codec_structs if isinstance(value, CodecStruct) else out.other
            group.total += total
            group.counts[cls] = group.counts.get(cls, 0) + total

        bypass = DONT_CACHE_INSIDE.get(cls)
        blocked = bypass(value) if bypass else ()
        for name, child in edges:
            target = id(child)
            totals[target] += total
            if name in blocked:
                bypassed[target] += regular + isolated
            else:
                normal[target] += regular
                bypassed[target] += isolated

    dfs.defined_references = len(defined)
    dfs.unknown_references = len(unknown)
    return out
