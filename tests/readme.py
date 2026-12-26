import json
from pathlib import Path
from types import SimpleNamespace

import beet
from beet.contrib.worldgen import WorldgenDensityFunction, WorldgenNoise

from rhombus import rho


def test_readme_example(monkeypatch):
    monkeypatch.setitem(rho.versions, "datapack", (125, 1))
    readme = (Path(__file__).parents[1] / "README.md").read_text(encoding="utf-8")
    example = readme.split("## Impressions", 1)[1].split("<h2>", 1)[0]
    code, plugin = [part.split("```", 1)[0] for part in example.split("```py\n")[1:]]
    namespace = {}
    exec(code, namespace)
    locations = [point[0] for point in namespace["points"]]
    assert all(x < y for x, y in zip(locations, locations[1:]))

    expected = json.loads(example.split("```json\n", 1)[1].split("```", 1)[0])
    files = dict(namespace["files"])
    assert files.keys() == {"demo:terrain", "demo:erosion"}
    assert json.loads(json.dumps(files["demo:erosion"].data)) == expected
    assert "demo:erosion" in json.dumps(files["demo:terrain"].data, allow_nan=False)

    exec(plugin, namespace)
    pack = beet.DataPack()
    namespace["beet_default"](SimpleNamespace(data=pack))
    assert (
        pack[WorldgenDensityFunction]["demo:terrain"].data == files["demo:terrain"].data
    )
    assert pack[WorldgenNoise]["demo:erosion"].data == files["demo:erosion"].data
