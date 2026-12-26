import math as pymath

import pytest

from rhombus import Density, math, rho
from rhombus.std.math import splines, trigonometry


def expand(value, files):
    if isinstance(value, dict):
        return {key: expand(item, files) for key, item in value.items()}
    if isinstance(value, list):
        return [expand(item, files) for item in value]
    if isinstance(value, str) and value in files:
        return expand(files[value], files)
    return value


@pytest.mark.parametrize("reduce", [math.smin, math.smax])
def test_smooth_partition_is_opt_in_and_preserves_left_fold(reduce, monkeypatch):
    monkeypatch.setitem(rho.versions, "datapack", (125, 1))
    inputs = [Density(f"demo:v{i}") for i in range(9)]
    settings = dict(smoothing_factor=0.25, degree=4)
    expected = inputs[0]
    for arg in inputs[1:]:
        expected = reduce(expected, arg, **settings)
    inline = reduce(*inputs, **settings)
    assert len(inline.compile("demo:root")) == 1
    assert inline.as_dict() == expected.as_dict()
    assert len(reduce(*inputs[:5], partition=True).compile("demo:root")) == 1
    split = reduce(*inputs, partition=True, **settings)
    files = {key: file.data for key, file in split.compile("demo:root")}
    assert len(files) == 2
    assert expand(files["demo:root"], files) == inline.as_dict()


@pytest.mark.parametrize(
    "function, sample, domain, points, version",
    [
        (math.sin, pymath.sin, (0, 2 * pymath.pi), 5, 125),
        (math.cos, pymath.cos, (0, 2 * pymath.pi), 5, 125),
        (math.arctan, pymath.atan, (-8, 8), 7, 125),
        (math.tanh, pymath.tanh, (-3.5, 3.5), 5, 112),
        (math.arsinh, pymath.asinh, (-60, 60), 14, 112),
    ],
)
def test_fixed_samples_are_reused_without_sharing_mutable_data(
    function, sample, domain, points, version, monkeypatch
):
    monkeypatch.setitem(rho.versions, "datapack", (version, 0))
    trigonometry._samples.cache_clear()
    original = splines.sample_spline_points
    expected = original(sample, domain, points)
    calls = []

    def counted(*args, **kwargs):
        calls.append(args)
        return original(*args, **kwargs)

    monkeypatch.setattr(splines, "sample_spline_points", counted)
    first = function("demo:a").as_dict()["spline"]
    first["points"].clear()
    second = function("demo:b").as_dict()["spline"]
    actual = [(p["location"], p["value"], p["derivative"]) for p in second["points"]]
    assert actual == expected
    assert len(calls) == 1
    assert first["coordinate"] != second["coordinate"]


def test_public_sampler_still_accepts_stateful_functions():
    factor = 1

    def scaled(x):
        return factor * x

    first = splines.sample_spline_points(scaled, (0, 1))
    factor = 2
    second = splines.sample_spline_points(scaled, (0, 1))
    assert first[-1][1] == 1
    assert second[-1][1] == 2
