"""Run from the checkout with python -m benchmarks.optimizer. No files are written."""

import json
from statistics import median
from time import perf_counter

from rhombus import Density, math
from rhombus.engine import analyze_complexity
from rhombus.engine.optimization import _count_cacheable_occurrences
from rhombus.library.vanilla import types as vt
from rhombus.std.math import trigonometry


def measure(action):
    start = perf_counter()
    result = action()
    return (perf_counter() - start) * 1000, result


def compare(action, check):
    timings = {False: [], True: []}
    for trial in range(5):
        results = {}
        for enabled in (False, True) if trial % 2 == 0 else (True, False):
            elapsed, results[enabled] = measure(lambda: action(enabled))
            timings[enabled].append(elapsed)
        check(results[False], results[True])
    return [median(values) for values in timings.values()]


def shared(depth):
    leaf = root = vt.constant(1)
    for _ in range(depth):
        root = vt.add(root, root)
    hash(root)
    assert _count_cacheable_occurrences(root)[leaf] == 2**depth
    assert analyze_complexity(root).density_functions.total == 2 ** (depth + 1) - 1
    assert not root.inscribed_toplevel_nodes
    actions = (
        lambda: _count_cacheable_occurrences(root),
        lambda: analyze_complexity(root),
        lambda: root.inscribed_toplevel_nodes,
    )
    times = [median(measure(action)[0] for _ in range(5)) for action in actions]
    print(
        f"{depth + 1} nodes: count {times[0]:.3f}, analysis {times[1]:.3f}, dependencies {times[2]:.3f}"
    )


def smooth(size):
    def compile_json(partition):
        inputs = [Density(f"demo:v{i}") for i in range(size)]
        files = math.smax(*inputs, partition=partition).compile("demo:root")
        return {
            key: json.dumps(file.data, separators=(",", ":")).encode()
            for key, file in files
        }

    def check(inline, partitioned):
        files = {key: json.loads(data) for key, data in partitioned.items()}

        def expand(value):
            if isinstance(value, dict):
                return {key: expand(item) for key, item in value.items()}
            if isinstance(value, str) and value in files:
                return expand(files[value])
            return value

        assert json.loads(inline["demo:root"]) == expand(files["demo:root"])

    normal, split = compare(compile_json, check)
    before, after = compile_json(False), compile_json(True)
    print(
        f"smax({size} inputs): {normal:.2f} -> {split:.2f}, "
        f"{sum(map(len, before.values()))} -> {sum(map(len, after.values()))} bytes, "
        f"{len(before)} -> {len(after)} files"
    )


def sine():
    def sample(reuse):
        trigonometry._samples.cache_clear()
        values = []
        for i in range(64):
            if not reuse:
                trigonometry._samples.cache_clear()
            values.append(math.sin(Density(f"demo:v{i}")).as_dict())
        return values

    def check(before, after):
        assert before == after

    before, after = compare(sample, check)
    print(f"64 sine expressions: {before:.2f} -> {after:.2f}")


if __name__ == "__main__":
    print(
        "Median milliseconds over five trials. Paired runs alternate execution order."
    )
    for depth in (8, 12, 18, 30):
        shared(depth)
    for size in (5, 9, 13):
        smooth(size)
    sine()
