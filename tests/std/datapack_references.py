import copy

import beet
import pytest
from beet.contrib.worldgen import WorldgenDensityFunction, WorldgenNoise

from rhombus import Density, Noise, rho
from rhombus.core import Reference
from rhombus.std.caching import cache_where


@pytest.fixture(autouse=True)
def datapack_version(monkeypatch):
    monkeypatch.setitem(rho.versions, "datapack", (125, 1))


def test_noise_and_density_can_share_a_name():
    pack = beet.DataPack()
    Noise(-5, [1]).named("seed").sample().implement(pack, "minecraft:seed")
    assert (
        pack[WorldgenDensityFunction]["minecraft:seed"].data["noise"]
        == "minecraft:seed"
    )
    assert "minecraft:seed" in pack[WorldgenNoise]


def test_reading_a_pack_preserves_noise_ids_and_definitions():
    pack = beet.DataPack()
    a = Noise(-5, [1], normalize="legacy").named("demo:a")
    b = Noise(-5, [1], normalize="legacy").named("demo:b")
    (a.sample() + b.sample()).implement(pack, "demo:root")

    restored = Density.from_datapack(pack, "demo:root")
    out = beet.DataPack()
    restored.implement(out, "demo:root")
    assert (
        out[WorldgenDensityFunction]["demo:root"].data
        == pack[WorldgenDensityFunction]["demo:root"].data
    )
    assert set(out[WorldgenNoise]) == {"demo:a", "demo:b"}
    for key in out[WorldgenNoise]:
        assert out[WorldgenNoise][key].data == pack[WorldgenNoise][key].data


def test_copying_named_resources_preserves_data():
    node = Noise(-5, [1]).named("demo:name").build()
    for clone in (copy.copy(node), copy.deepcopy(node)):
        assert clone.identifier == "demo:name"
        assert clone.serialize_toplevel() == node.serialize_toplevel()
        assert clone == node
        assert hash(clone) == hash(node)


def test_unknown_referenced_definition_keeps_its_shape():
    pack = beet.DataPack()
    custom = {"type": "demo:custom", "strength": 3}
    pack["demo:input"] = WorldgenDensityFunction(custom)
    pack["demo:root"] = WorldgenDensityFunction(
        {"type": "minecraft:add", "left": "demo:input", "right": 1}
    )
    with pytest.warns(UserWarning, match="demo:custom"):
        files = Density.from_datapack(pack, "demo:root").compile("demo:root")
    assert dict(files)["demo:input"].data == custom


def test_conflicting_definitions_fail_before_writing():
    pack = beet.DataPack()
    a = Density(1).named("demo:shared")
    b = Density(2).named("demo:shared")
    with pytest.raises(ValueError, match="demo:shared"):
        (a + b).implement(pack, "demo:root")
    assert not pack[WorldgenDensityFunction]
    with pytest.raises(ValueError, match="demo:shared"):
        (a + 1).compile("demo:shared")
    bare = Density(Reference("shared", Density(1).build()))
    with pytest.raises(ValueError, match="minecraft:shared"):
        (bare + Density(2).named("minecraft:shared")).compile("demo:root")


def test_same_noise_name_requires_the_same_definition():
    a = Noise(-5, [1]).named("demo:shared").sample()
    b = Noise(-6, [1]).named("demo:shared").sample()
    with pytest.raises(ValueError, match="demo:shared"):
        (a + b).compile("demo:root")
    files = (a + Noise(-5, [1]).named("demo:shared").sample()).compile("demo:root")
    assert len(files) == 2


def test_reference_may_be_aliased_but_not_overwrite_its_target():
    pack = beet.DataPack()
    pack["demo:input"] = WorldgenDensityFunction(7)
    with pytest.raises(ValueError, match="demo:input"):
        Density("demo:input").implement(pack)
    assert pack[WorldgenDensityFunction]["demo:input"].data == 7
    Density("demo:input").implement(pack, "demo:copy")
    assert "demo:input" in pack[WorldgenDensityFunction]["demo:copy"].data.values()


def test_reject_cycles_across_generated_files():
    with pytest.raises(ValueError, match="minecraft:input"):
        (Density(Reference("input")) + 1).compile("input")
    with pytest.raises(ValueError, match="demo:a"):
        Density("demo:a").named("demo:a").compile()
    a = Density("demo:b").named("demo:a")
    b = Density("demo:a").named("demo:b")
    with pytest.raises(ValueError, match="demo:a"):
        (a + b).compile("demo:root")


def test_external_noise_is_only_a_dependency():
    noise = Noise.refer("demo:input")
    with pytest.raises(ValueError, match="demo:input"):
        noise.compile()
    files = noise.sample().compile("demo:input")
    assert len(files) == 1
    assert dict(files)["demo:input"].data["noise"] == "demo:input"


def test_caching_a_partition_keeps_the_input_file():
    expr = cache_where(
        Density.partitioned(1.0),
        target_types=[Reference],
        min_size=1,
        min_occurrences=1,
    )
    root = expr.build().identifier
    files = {key: file.data for key, file in expr.compile()}
    assert len(files) == 2
    assert files[files[root]["input"]] == 1


def test_explicit_alias_only_replaces_a_generated_root_name():
    named = Density(5).named("demo:name").compile("demo:copy")
    assert set(dict(named)) == {"demo:name", "demo:copy"}
    generated = Density.partitioned(5).compile("demo:copy")
    assert set(dict(generated)) == {"demo:copy"}


@pytest.mark.parametrize("inline", [False, True])
def test_shared_references_are_resolved_once_per_read(monkeypatch, inline):
    monkeypatch.setattr(rho, "deserialize_references_inline", inline)
    pack = beet.DataPack()
    pack["minecraft:leaf"] = WorldgenDensityFunction(5)
    pack["demo:root"] = WorldgenDensityFunction(
        {"type": "minecraft:add", "left": "leaf", "right": "minecraft:leaf"}
    )
    expr = Density.from_datapack(pack, "demo:root")
    node = expr.build()
    assert node.left is node.right
    assert node.left.serialize_inline() == (5 if inline else "minecraft:leaf")
    pack["minecraft:leaf"] = WorldgenDensityFunction(6)
    assert expr.build().left.serialize_toplevel() == 6


def test_cycle_reports_the_path_and_does_not_poison_later_reads():
    pack = beet.DataPack()
    for key, other in [("demo:a", "demo:b"), ("demo:b", "demo:a")]:
        pack[key] = WorldgenDensityFunction(
            {"type": "minecraft:add", "left": other, "right": 1}
        )
    expr = Density.from_datapack(pack, "demo:a")
    with pytest.raises(ValueError, match="demo:b -> demo:a -> demo:b"):
        expr.build()
    pack["demo:b"] = WorldgenDensityFunction(2)
    assert expr.build().left.serialize_toplevel() == 2


def test_cycle_in_optional_field():
    pack = beet.DataPack()
    pack["demo:a"] = WorldgenDensityFunction(
        {"type": "minecraft:domain_warp", "input": 1, "offset_x": "demo:a"}
    )
    with pytest.raises(ValueError, match="demo:a -> demo:a"):
        Density.from_datapack(pack, "demo:a").build()
