import asyncio
import json
import threading
from unittest.mock import AsyncMock

from beet.contrib.worldgen import WorldgenBiome, WorldgenDensityFunction
from typer.testing import CliRunner
from watchdog.events import FileMovedEvent

from rhombus import Noise, preview
from rhombus._cli import cli
from rhombus.preview._service import (
    RhombusFilewatcher,
    RhombusPreviewService,
    resources_from_datapack,
)


def files(service):
    return {
        entry["id"]: json.loads(entry["content"])
        for entry in service.get_data()["latest_data"]
    }


def test_preview_compiles_named_noise():
    noise = Noise(-9, [1]).named("demo:seed")
    service = RhombusPreviewService(None, [noise, ("demo:seed", noise)])
    service.rebuild_all()
    assert files(service) == {"demo:seed": noise.as_dict()}
    assert service.get_data()["latest_data"][0]["registry"] == "worldgen/noise"


def test_cli_reloads_files_and_keeps_good_snapshot_on_error(tmp_path, monkeypatch):
    folder = tmp_path / "data/demo/worldgen/density_function"
    folder.mkdir(parents=True)
    old, edited, new = (folder / f"{name}.json" for name in ("old", "edited", "new"))
    old.write_text("1")
    edited.write_text("2")

    args = {}
    monkeypatch.setattr(preview, "serve", lambda **kwargs: args.update(kwargs))
    result = CliRunner().invoke(cli, ["preview", str(tmp_path)])
    assert result.exit_code == 0, result.output
    service = RhombusPreviewService(items=[], **args)
    service.rebuild_all()
    assert files(service) == {"demo:old": 1, "demo:edited": 2}
    before = service.get_data()["revision"]

    old.unlink()
    edited.write_text("3")
    new.write_text("{")
    service.rebuild_all()
    failed = service.get_data()
    assert failed["revision"] == before + 1
    assert failed["stale"] and "demo:new" in failed["last_error"]
    assert files(service) == {"demo:old": 1, "demo:edited": 2}

    new.write_text("4")
    service.rebuild_all()
    after = service.get_data()
    assert after["revision"] == before + 2
    assert not after["stale"] and after["last_error"] is None
    assert files(service) == {"demo:edited": 3, "demo:new": 4}


def test_path_backed_resources_keep_custom_registries_and_overlays(tmp_path):
    folder = tmp_path / "data/demo/worldgen/biome"
    overlay = tmp_path / "custom/data/demo/worldgen/biome"
    folder.mkdir(parents=True)
    overlay.mkdir(parents=True)
    (folder / "test.json").write_text('{"value": 1}')
    (overlay / "test.json").write_text('{"value": 2}')
    resources = resources_from_datapack(
        tmp_path, overlays=["custom"], additional_registries=iter([WorldgenBiome])
    )
    service = RhombusPreviewService(tmp_path, resources)
    service.rebuild_all()
    assert files(service) == {"demo:test": {"value": 2}}
    (overlay / "test.json").write_text('{"value": 3}')
    service.rebuild_all()
    assert files(service) == {"demo:test": {"value": 3}}


def test_watcher_does_not_publish_during_a_rebuild(tmp_path):
    path = tmp_path / "pack.zip"
    service = RhombusPreviewService(path, [("demo:v", WorldgenDensityFunction(1))])
    service.rebuild_all()
    before = service.get_data()
    watcher = RhombusFilewatcher(service, watch_file=path.name)
    watcher.on_moved(FileMovedEvent(str(tmp_path / "pack.tmp"), str(path)))
    assert service.rebuild_event.is_set()
    assert service.get_data() == before

    entered, finish = threading.Event(), threading.Event()

    def load():
        entered.set()
        assert finish.wait(5)
        return [("demo:new", WorldgenDensityFunction(2))]

    service.loader = load
    worker = threading.Thread(target=service.rebuild_all)
    worker.start()
    try:
        assert entered.wait(5)
        assert service.get_data() == before
    finally:
        finish.set()
        worker.join(timeout=5)

    assert service.get_data()["revision"] == before["revision"] + 1
    assert files(service) == {"demo:v": 1, "demo:new": 2}


def test_data_route_reuses_encoding_and_requires_opt_in_for_other_origins():
    async def request(service, origin):
        messages = []

        async def send(message):
            messages.append(message)

        scope = {
            "type": "http",
            "method": "GET",
            "path": "/data",
            "query_string": b"",
            "headers": [(b"origin", origin)],
        }
        await service.app(scope, None, send)
        start, data = messages
        assert start["status"] == 200
        headers = dict(start["headers"])
        assert b"access-control-allow-credentials" not in headers
        return headers.get(b"access-control-allow-origin"), data["body"]

    dev = b"http://localhost:5173"
    service = RhombusPreviewService(None, [("demo:v", WorldgenDensityFunction(1))])
    service.rebuild_all()
    origin, first = asyncio.run(request(service, dev))
    assert origin is None
    assert first is asyncio.run(request(service, dev))[1]
    assert json.loads(first) == service.get_data()

    service = RhombusPreviewService(None, [], allow_origins=[dev.decode()])
    assert asyncio.run(request(service, dev))[0] == dev
    assert asyncio.run(request(service, b"https://example.invalid"))[0] is None


def test_events_identify_published_snapshots_including_encoder_failures():
    async def check():
        service = RhombusPreviewService(None, [("demo:v", WorldgenDensityFunction(1))])
        service.rebuild_all()
        request = AsyncMock()
        request.is_disconnected.return_value = False
        stream = (await service.get_events(request)).body_iterator
        assert (await anext(stream)).startswith("retry:")
        before = service.get_data()
        assert await anext(stream) == f"id: {before['revision']}\ndata: update\n\n"
        broken = WorldgenDensityFunction(2)
        broken.encoder = lambda value: "NaN"
        service.items = [("demo:v", broken)]
        service.rebuild_all()
        after = service.get_data()
        assert after["stale"] and after["latest_data"] == before["latest_data"]
        assert "demo:v" in after["last_error"]
        update = await asyncio.wait_for(anext(stream), 3)
        assert update == f"id: {after['revision']}\ndata: update\n\n"
        await stream.aclose()

    asyncio.run(check())
