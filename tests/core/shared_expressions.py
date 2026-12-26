from collections import Counter

from rhombus.core import DatapackResource, Reference, constant, walk
from rhombus.engine import (
    Conditions,
    analyze_complexity,
    count_node_values,
    optimize_density_function,
    transform_density_tree,
)
from rhombus.engine.optimization import _count_cacheable_occurrences
from rhombus.library.vanilla import types as vt


def test_shared_subtrees_keep_multiplicities_without_expansion(monkeypatch):
    leaf = Reference("demo:leaf", constant(1))
    root = leaf
    depth = 26
    for _ in range(depth):
        root = vt.add(root, root)

    # Guard the work directly so a regression fails before expanding 2**26 paths.
    reads = 0
    fields = vt.add.fields

    def counted_fields(node):
        nonlocal reads
        reads += 1
        assert reads < 10 * depth
        return fields.__get__(node)

    monkeypatch.setattr(vt.add, "fields", property(counted_fields))
    assert root.inscribed_toplevel_nodes == {leaf}
    assert _count_cacheable_occurrences(root)[leaf] == 2**depth
    assert count_node_values(root)[leaf.definition] == 2**depth
    info = analyze_complexity(root).density_functions
    assert info.defined_reference_uses == 2**depth
    assert info.defined_references == 1
    assert info.effective == info.total == 2 ** (depth + 1) - 1


def test_equal_objects_and_uneven_paths_match_expanded_walk():
    a = vt.add(1, 2)
    b = vt.add(1, 2)
    root = vt.add(a, vt.add(a, b))
    assert a == b and a is not b
    assert (
        count_node_values(root)
        == _count_cacheable_occurrences(root)
        == Counter(walk(root))
    )


def test_nested_containers_in_resource_definitions():
    class Container(DatapackResource):
        entries: dict[str, list[Reference]]

    inner = Reference("demo:value", constant(1))
    outer = Container({"a": [inner, inner]}).named("demo:container")
    assert outer.inscribed_toplevel_nodes == {outer, inner}
    assert count_node_values(outer)[inner] == 2
    assert not Container.refer("demo:external").inscribed_toplevel_nodes


def test_extension_can_still_supply_dependencies_outside_its_fields():
    dependency = Reference("demo:extra", constant(1))

    class Custom(vt.abs):
        @property
        def inscribed_toplevel_nodes(self):
            return super().inscribed_toplevel_nodes | {dependency}

    inner = Reference("demo:input", constant(2))
    node = Custom(inner)
    assert vt.add(node, node).inscribed_toplevel_nodes == {inner, dependency}


def test_spline_points_are_transformed_without_caching_codec_structs():
    sample = vt.noise(vt.NoiseDefinition.refer("demo:noise"), 1, 1)
    nested = vt.SplineConfig(
        constant(0), [vt.SplinePoint(0, sample, 0), vt.SplinePoint(1, sample, 0)]
    )
    spline = vt.spline(vt.SplineConfig(constant(0), [vt.SplinePoint(0, nested, 0)]))

    optimized, replacements = optimize_density_function(spline)
    points = optimized.spline.points[0].value.points
    assert set(replacements) == {sample}
    assert points[0].value is points[1].value
    assert isinstance(points[0].value, Reference)
    assert points[0].value.definition == vt.cache(sample)
    assert nested.points[0].value is sample

    transformed, _ = transform_density_tree(
        spline, Conditions.is_of_type(vt.noise), transformer=vt.cache
    )
    assert transformed.spline.points[0].value.points[0].value == vt.cache(sample)


def test_outer_cache_does_not_merge_repetitions_within_its_input():
    sample = vt.noise(vt.NoiseDefinition(-5, [1.0]), 1, 1)
    cached = vt.cache(vt.add(sample, sample))
    info = analyze_complexity(vt.add(cached, cached))
    assert info.density_functions.total_counts[vt.noise] == 4
    assert info.density_functions.effective_counts[vt.noise] == 2
    assert info.datapack_resources.total_uses == 4
    assert info.datapack_resources.effective_uses == 2
    assert info.datapack_resources.unique_definitions == 1


def test_warped_paths_bypass_only_the_input():
    sample = vt.noise(vt.NoiseDefinition.refer("demo:noise"), 1, 1)
    root = vt.domain_warp(vt.add(sample, sample), offset_x=sample)
    assert count_node_values(root)[sample] == 3
    assert _count_cacheable_occurrences(root)[sample] == 1
    assert not optimize_density_function(root)[1]

    cached = vt.cache(sample)
    root = vt.domain_warp(vt.add(cached, cached), offset_x=cached, offset_z=cached)
    info = analyze_complexity(root).density_functions
    assert info.total_counts[vt.noise] == 4
    assert info.effective_counts[vt.noise] == 3


def test_shared_named_definition_has_only_one_output_across_cache_scopes():
    sample = vt.noise(vt.NoiseDefinition.refer("demo:noise"), 1, 1)
    ref = Reference("demo:sample", sample)
    root = vt.add(vt.add(ref, ref), vt.domain_warp(ref, offset_x=1))
    optimized, _ = optimize_density_function(root)
    assert optimized.left.left is optimized.right.input
    assert (
        sum(
            node.identifier == "demo:sample"
            for node in optimized.inscribed_toplevel_nodes
        )
        == 1
    )
