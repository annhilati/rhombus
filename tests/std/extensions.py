import pytest

from rhombus import Density, lithostitched, moredfs, rho, vanilla
from rhombus.core import syntax
from rhombus.core.environment import ModExtension, RhombusEnvironment
from rhombus.core.node import deserialize_any_inline


@pytest.fixture(autouse=True)
def extensions():
    with rho._ctxvar.set(RhombusEnvironment()):
        rho.require({vanilla: ..., moredfs: ..., lithostitched: ...})
        yield


def test_distance_preserves_every_coordinate():
    expr = moredfs.distance(
        moredfs.DistanceMetric.Euclidean(),
        (0, 0, "demo:z"),
        (3, 4, moredfs.y()),
    )
    data = expr.as_dict()
    assert data["point1"] == [0, 0, "demo:z"]
    assert data["point2"] == [3, 4, {"type": "moredfs:y"}]
    assert Density.from_dict(data).as_dict() == data


def test_distance_rejects_mismatched_dimensions():
    with pytest.raises(ValueError, match="dimension"):
        moredfs.distance(moredfs.DistanceMetric.Euclidean(), (1,), (2, 3)).build()


@pytest.mark.parametrize("size", [(1,), (1, 2, 3)])
def test_fixed_tuples_require_the_declared_length(size):
    with pytest.raises(ValueError):
        moredfs.single_channel_image_tessellation("image", size).build()
    with pytest.raises(ValueError):
        deserialize_any_inline(list(size), tuple[int, int])


@pytest.mark.parametrize(
    "version, expected", [("2.1.1", "moredfs:sine"), ("2.1.2", "moredfs:sin")]
)
def test_sine_uses_extension_version_and_accepts_both_ids(version, expected):
    rho.require({moredfs: version})
    assert moredfs.sin(1).as_dict()["type"] == expected
    for name in ("moredfs:sine", "moredfs:sin"):
        node = Density.from_dict({"type": name, "input": 1}).build()
        assert isinstance(node, moredfs.types.sin)
        assert node.serialize_toplevel() == {"type": expected, "input": 1}


def test_extension_aliases_preserve_explicit_keys():
    extension = ModExtension(
        "demo",
        density_functions={
            "moredfs:sine": moredfs.types.cos,
            "demo:sine": moredfs.types.sin,
        },
    )
    extension.apply(rho)
    registry = rho.density_function_type_deserialization_register
    assert registry["moredfs:sine"] is moredfs.types.cos
    assert registry["demo:sine"] is moredfs.types.sin


def test_legacy_random_sampler_round_trips_and_upgrades():
    rho.require({moredfs: "2.1.1"})
    expr = moredfs.value_noise(moredfs.RandomSampler.Poisson(2), 1, 1, 1, "lerp")
    data = expr.as_dict()
    assert data["sampler"] == {"type": "moredfs:poisson", "lambda": 2}
    restored = Density.from_dict(data).build()
    assert restored.serialize_toplevel() == data
    rho.require({moredfs: "2.1.2"})
    expected = {"type": "poisson", "lambda": 2}
    assert restored.serialize_toplevel()["sampler"] == expected
    assert Density.from_dict(data).as_dict()["sampler"] == expected
    assert data["sampler"]["type"] == "moredfs:poisson"


def test_select_reads_previous_output_and_writes_flat_fields():
    fields = {
        "input": "demo:selector",
        "fallback": 0,
        "selections": [
            {"range": 1, "function": 10},
            {"range": [2, 4], "function": "demo:choice"},
        ],
    }
    data = {"type": "lithostitched:select", **fields}
    old = {"type": "lithostitched:select", "select": fields}
    expr = lithostitched.select("demo:selector", 0, [(1, 10), ((2, 4), "demo:choice")])
    assert expr.as_dict() == data
    assert Density.from_dict(data).as_dict() == data
    assert Density.from_dict(old).as_dict() == data
    assert lithostitched.types.select.__rhombus_namespace__ == "lithostitched"


def test_select_range_requires_two_endpoints():
    with (
        pytest.warns(UserWarning, match="select.selections"),
        pytest.raises(ValueError),
    ):
        lithostitched.select(1, 0, [((2, 3, 4), 5)]).as_dict()
    with pytest.raises(ValueError):
        Density.from_dict(
            {
                "type": "lithostitched:select",
                "input": 1,
                "fallback": 0,
                "selections": [{"range": [2, 3, 4], "function": 5}],
            }
        ).build()


def test_fallback_wraps_values_in_a_transformed_block():
    scope = syntax.get_syntax_helpers()
    source = """from rhombus import Density, moredfs
with moredfs.fallback(-1):
    result = Density("demo:value")
"""
    exec(syntax.compile_module_source(source, "<fallback>"), scope)
    assert scope["result"].as_dict() == {
        "type": "moredfs:or_else",
        "argument": "demo:value",
        "fallback": -1,
    }
