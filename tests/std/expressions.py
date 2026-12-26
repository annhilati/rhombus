import pytest

from rhombus import Density, Noise, coords, maps, math, rho
from rhombus.library.vanilla import types as vt
from rhombus.std.noise import end_islands, weird_scaled_sampler


@pytest.fixture(autouse=True)
def datapack_version(monkeypatch):
    monkeypatch.setitem(rho.versions, "datapack", (125, 1))


@pytest.mark.parametrize("version", [112, 113, 117, 118, 125.1])
def test_shifted_noise_keeps_offsets_across_versions(version):
    rho.set_version(datapack=version)
    noise = Noise(-5, [1])
    assert noise.sample().as_dict()["type"] == "minecraft:noise"
    tree = noise.sample(shift_x=9, shift_y="demo:y", shift_z=-1).as_dict()
    expected = "minecraft:shifted_noise" if version < 118 else "minecraft:noise"
    assert tree["type"] == expected
    assert (tree["shift_x"], tree["shift_y"], tree["shift_z"]) == (9, "demo:y", -1)


@pytest.mark.parametrize(
    "mapper, thresholds, factors",
    [
        ("type_1", [-0.5, 0, 0.5], [0.75, 1, 1.5, 2]),
        ("type_2", [-0.75, -0.5, 0.5, 0.75], [0.5, 0.75, 1, 2, 3]),
    ],
)
def test_scaled_sampler_uses_matching_noise_scales(mapper, thresholds, factors):
    sampler = weird_scaled_sampler(1, Noise(-5, [1]).named("demo:n"), mapper)
    rho.set_version(datapack=103)
    assert sampler.as_dict()["rarity_value_mapper"] == mapper
    rho.set_version(datapack=104)
    assert sampler.as_dict()["type"] == "minecraft:interval_select"
    rho.set_version(datapack=125.1)
    tree = sampler.as_dict()
    assert tree["thresholds"] == thresholds
    for branch, factor in zip(tree["functions"], factors, strict=True):
        assert branch["type"] == "minecraft:mul"
        assert branch["right"] == factor
        assert branch["left"]["type"] == "minecraft:abs"
        sample = branch["left"]["input"]
        assert sample["noise"] == "demo:n"
        assert sample["xz_scale"] == sample["y_scale"] == 1 / factor


@pytest.mark.parametrize("value, expected", [(-1, 0), (5, 5), (11, 10)])
def test_dynamic_clamp(value, expected):
    def evaluate(node):
        if isinstance(node, str):
            return {"demo:min": 0, "demo:max": 10}[node]
        if isinstance(node, dict):
            op = {"minecraft:min": min, "minecraft:max": max}[node["type"]]
            return op(evaluate(node["left"]), evaluate(node["right"]))
        return node

    for lower, upper in [(0, "demo:max"), ("demo:min", 10), ("demo:min", "demo:max")]:
        assert evaluate(math.clamp(value, lower, upper).as_dict()) == expected
    assert math.clamp(value, 0, 10).as_dict()["type"] == "minecraft:clamp"


def test_zero_slice_applies_to_each_requested_axis():
    tree = coords.slice(coords.y(), x=0, y=0, z=0).as_dict()
    for axis in "zyx":
        assert tree["axis"] == axis
        assert tree["coordinate"] == 0
        tree = tree["input"]
    assert maps.flatten(coords.y()).as_dict()["coordinate"] == 0
    assert end_islands().as_dict()["left"]["coordinate"] == 0


def test_constant_pins_omit_other_axes_and_truncate_towards_zero():
    rho.set_version(datapack=113)
    y = coords.y()
    assert coords.domain_pin(y).as_dict() == y.as_dict()
    for value in (12, -3.75, 0.9):
        tree = coords.domain_pin(y, y=value).as_dict()
        assert tree["axis"] == "y"
        assert tree["input"] == y.as_dict()
        assert type(tree["coordinate"]) is int
        assert tree["coordinate"] == int(value)


def test_dynamic_pin_truncates_target_before_subtracting_position():
    tree = coords.domain_pin(1, y="demo:target", z=-2.5).as_dict()
    assert "offset_x" not in tree and "offset_z" not in tree
    assert tree["input"]["axis"] == "z"
    assert tree["input"]["coordinate"] == -2
    offset = tree["offset_y"]
    assert offset["type"] == "minecraft:sub"
    assert offset["left"]["type"] == "minecraft:truncate"
    assert offset["left"]["input"] == "demo:target"
    assert offset["right"] == coords.y().as_dict()


@pytest.mark.parametrize("axis", ["x", "y", "z"])
@pytest.mark.parametrize("slope, intercept", [(1, 0), (-3, 5)])
def test_extrapolation_keeps_slope_and_bounds_endpoints(axis, slope, intercept):
    tree = coords.gradient(axis, 0, 1, intercept, intercept + slope).as_dict()
    scale = 1
    if tree["type"] == "minecraft:mul":
        scale = tree["right"]
        tree = tree["left"]
    for side in ("from", "to"):
        value = tree[side + "_value"]
        assert abs(value) <= vt.literal_number_limit
        assert value * scale == pytest.approx(
            tree[side + "_coordinate"] * slope + intercept
        )
    if axis != "y":
        assert tree["from_coordinate"] == -30_000_000
        assert tree["to_coordinate"] == 30_000_000


def test_absolute_anchor_cannot_coincide_with_other_endpoint():
    with pytest.raises(ValueError, match="must not be equal"):
        coords.gradient("y", 1, coords.VerticalAnchor.Absolute(1), 0, 1).build()


def test_legacy_extrapolation_keeps_its_vertical_limits():
    rho.set_version(datapack=112)
    tree = coords.gradient("y", 0, 1, 0, 1).as_dict()
    assert tree["from_y"] == tree["from_value"] == -4064
    assert tree["to_y"] == tree["to_value"] == 4062


@pytest.mark.parametrize("exponent", [-4, -2, -1, 0, 1, 2, 3, 4, 5.0, 13])
def test_legacy_power(exponent):
    rho.set_version(datapack=112)

    def evaluate(node):
        if isinstance(node, vt.constant):
            return node.value
        if isinstance(node, vt.mul):
            return evaluate(node.left) * evaluate(node.right)
        if isinstance(node, vt.reciprocal):
            return 1 / evaluate(node.input)
        assert isinstance(node, (vt.square, vt.cube))
        return evaluate(node.input) ** (2 if isinstance(node, vt.square) else 3)

    assert evaluate((Density(-2) ** exponent).build()) == (-2) ** exponent


@pytest.mark.parametrize("exponent", [0.5, -2.5, "demo:exponent"])
def test_legacy_power_rejects_non_integer_exponents(exponent):
    rho.set_version(datapack=112)
    with pytest.raises(ValueError, match="integer"):
        (Density(2) ** exponent).build()
