import contextvars
import subprocess
import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import beet
import pytest
from beet.contrib.worldgen import WorldgenDensityFunction

from rhombus import Density, implementation, macro, rho, upscale
from rhombus.core import DatapackNode, RhombusEnvironment, utils
from rhombus.core.deferred import (
    LazyDispatcher,
    has_implementation_registrations,
    register_implementation,
)
from rhombus.core.environment import parse_version_specifier


def test_import_preserves_process_diagnostics_and_does_not_go_online():
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
import warnings
from unittest.mock import patch

original = sys.excepthook, warnings.showwarning, sys.getrecursionlimit()
with patch("urllib.request.urlopen", side_effect=AssertionError("unexpected network access")):
    import rhombus
    assert rhombus.rho.datapack_version == 125.1
assert (sys.excepthook, warnings.showwarning, sys.getrecursionlimit()) == original
""",
        ],
        check=True,
    )


def test_metadata_index_and_explicit_refresh(monkeypatch):
    loads = []
    refreshes = []

    def snapshot():
        loads.append(True)
        return [{"id": "test-version", "data_pack_version": 111}]

    def refresh():
        refreshes.append(True)
        return [
            {
                "id": "new-version",
                "data_pack_version": 125,
                "data_pack_version_minor": 1,
            }
        ]

    monkeypatch.setattr(utils, "_MISODE_VERSIONS_CACHE", None)
    monkeypatch.setattr(utils, "_ONLINE_FETCH_ATTEMPTED", False)
    monkeypatch.setattr(utils, "_load_snapshot_versions", snapshot)
    monkeypatch.setattr(utils, "_fetch_online_versions", refresh)
    assert parse_version_specifier(111.0, is_game_version=True) == (111, 0)
    assert parse_version_specifier((125, 1), is_game_version=True) == (125, 1)
    assert parse_version_specifier("test-version", is_game_version=True) == (111, 0)
    assert not refreshes
    env = RhombusEnvironment()
    env.set_version(minecraft="new-version")
    assert env.versions["datapack"] == (125, 1)
    assert utils.get_Minecraft_datapack_version("new-version") == 125.1
    assert utils.get_Minecraft_datapack_version("test-version") == 111
    assert len(loads) == len(refreshes) == 1


def test_fresh_contexts_have_independent_vanilla_registries():
    first, second = contextvars.Context(), contextvars.Context()
    a = first.run(rho._get_instance)
    b = second.run(rho._get_instance)
    assert a is not b
    assert "minecraft:add" in a.density_function_type_deserialization_register
    a.density_function_type_deserialization_register.clear()
    assert "minecraft:add" in b.density_function_type_deserialization_register
    a.set_version(datapack=117)
    assert b.datapack_version == 125.1
    expr = upscale(1)
    with pytest.warns(UserWarning, match="cell size"):
        assert first.run(expr.as_dict)["type"] == "minecraft:interpolated"
    assert second.run(expr.as_dict)["type"] == "minecraft:upscale"
    with pytest.warns(UserWarning, match="cell size"):
        assert first.run(expr.as_dict)["type"] == "minecraft:interpolated"


def test_explicit_environment_applies_to_nested_builds():
    parent = rho._get_instance()
    env = RhombusEnvironment()
    env.set_version(datapack=120)
    child = LazyDispatcher(lambda: rho.datapack_version)()
    outer = LazyDispatcher(lambda: child.build())()
    assert outer.build(env=env) == 120
    assert rho._get_instance() is parent


def test_dispatch_does_not_reuse_results_from_other_contexts_or_mutated_packs():
    first, second = contextvars.Context(), contextvars.Context()
    expr = LazyDispatcher(lambda: rho._get_instance())()
    assert first.run(expr.build) is not second.run(expr.build)

    env = RhombusEnvironment()
    env.datapack = beet.DataPack()
    leaf = LazyDispatcher(lambda: Density("test:leaf").build().definition.value)()
    for value in (1, 2):
        env.datapack["test:leaf"] = WorldgenDensityFunction(value)
        assert leaf.build(env=env) == value


def test_nested_build_preserves_parent_implementations():
    @macro
    def parent():
        @implementation
        def result():
            return 7

        (Density(1) + 2).build()

    assert parent().build().value == 7
    assert not has_implementation_registrations()


def test_failed_dispatch_restores_outer_registration():
    def fail():
        register_implementation(lambda: "wrong")
        raise ValueError("failed child")

    def outer():
        register_implementation(lambda: "outer")
        with pytest.raises(ValueError, match="failed child"):
            LazyDispatcher(fail)().build()

    assert LazyDispatcher(outer)().build() == "outer"
    assert not has_implementation_registrations()
    with pytest.raises(RuntimeError, match="inside a macro"):
        register_implementation(lambda: "outside")


def test_concurrent_builds_keep_their_own_registrations():
    ready = Barrier(2, timeout=5)

    def versioned():
        version = rho.datapack_version
        register_implementation(lambda: version)
        ready.wait()

    expr = LazyDispatcher(versioned)()

    def build(version):
        env = RhombusEnvironment()
        env.set_version(datapack=version)
        return expr.build(env=env)

    with ThreadPoolExecutor(max_workers=2) as workers:
        assert list(workers.map(build, [100, 125])) == [100, 125]


def test_ambiguous_ranges_report_the_macro():
    def overlap():
        register_implementation(lambda: "early", until=125)
        register_implementation(lambda: "late", since=118)

    env = RhombusEnvironment()
    env.set_version(datapack=118)
    with pytest.raises(ValueError, match="Multiple matching implementations.*overlap"):
        LazyDispatcher(overlap)().build(env=env)


def test_until_also_requires_an_installed_extension():
    def optional():
        register_implementation(lambda: "legacy", until=("test_mod", "1.5"))
        register_implementation(lambda: "default")

    assert LazyDispatcher(optional)().build(env=RhombusEnvironment()) == "default"


def test_upscale_range_boundaries(monkeypatch):
    expr = upscale(1, x_cell_size=2, z_cell_size=3)
    monkeypatch.setitem(rho.versions, "datapack", (117, 0))
    with pytest.warns(UserWarning, match="cell size"):
        legacy = expr.as_dict()
    assert legacy["type"] == "minecraft:interpolated"
    assert "cell_size_xz" not in legacy
    for version in (118, 124):
        rho.set_version(datapack=version)
        with pytest.raises(ValueError, match="identical"):
            expr.build()
    rho.set_version(datapack=125)
    assert expr.as_dict()["type"] == "minecraft:upscale"


def test_class_range_checked_at_serialization(monkeypatch):
    class Limited(DatapackNode, versions=(118, 125)):
        value: int

    node = Limited(1)
    monkeypatch.setitem(rho.versions, "datapack", (117, 0))
    for version in (117, 125):
        rho.set_version(datapack=version)
        with pytest.warns(UserWarning, match="Limited is unavailable"):
            node.serialize_toplevel()
    rho.set_version(datapack=118)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert node.serialize_toplevel() == {"value": 1}
