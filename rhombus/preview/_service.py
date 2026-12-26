from __future__ import annotations

import ast
import asyncio
import contextlib
import contextvars
import importlib.resources
import json
import os
import sys
import threading
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, Literal

import beet
import beet.contrib.worldgen as beet_worldgen
import fastapi
import uvicorn
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from rich import print
from rich.markup import escape
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer
from watchdog.observers.api import BaseObserver

from rhombus.core.models import DatapackNode
from rhombus.core.utils import BeetFile
from rhombus.std.builtin import RhombusObject

type PreviewItem = RhombusObject | tuple[str, RhombusObject | DatapackNode | BeetFile]
type Loader = Callable[[], Iterable[PreviewItem]]


class _DatapackResources(list[tuple[str, BeetFile]]):
    """Keep the original selection when a path-backed list is passed to the service."""

    def __init__(self, load: Callable[[], list[tuple[str, BeetFile]]]):
        self.load = load
        super().__init__(load())


class _Snapshot:
    """Publish metadata and encoded files together, once per completed attempt."""

    def __init__(self, revision: int, files: list[dict], error: str | None = None):
        self.revision = revision
        self.files = files
        self.body = json.dumps({
            "revision": revision,
            "last_change": time.time(),
            "latest_data": files,
            "last_error": error,
            "stale": error is not None,
        }, allow_nan=False).encode()


def _invalid_constant(value: str):
    raise ValueError(f"Invalid JSON constant {value}")


def _encode_file(identifier: str, file: BeetFile) -> dict:
    language = getattr(file, "extension", ".json").lstrip(".")
    if hasattr(file, "encoder") and hasattr(file, "data"):
        content = file.encoder(file.data)
    else:
        content = file.text if hasattr(file, "text") else str(file)
    # Beet reads files lazily. Validate even custom encoders before publishing.
    if language == "json" and isinstance(content, str):
        json.loads(content, parse_constant=_invalid_constant)
    return {
        "registry": "/".join(file.scope),
        "id": identifier,
        "content": content,
        "language": language,
    }


def _get_relaunch_cmd():
    cmd = [sys.executable] + sys.argv
    if (
        os.name == "nt"
        and not sys.argv[0].endswith((".py", ".exe"))
        and os.path.exists(sys.argv[0] + ".exe")
    ):
        cmd = [sys.argv[0] + ".exe"] + sys.argv[1:]
    return cmd


class RhombusFilewatcher(FileSystemEventHandler):
    def __init__(self, service: RhombusPreviewService, watch_file: str | None = None):
        super().__init__()
        self.service = service
        self.watch_file = watch_file

    def trigger(
        self, action: Literal["Created", "Deleted", "Changed", "Moved"], path: str
    ):
        if any(part in Path(path).parts for part in [".git", "__pycache__"]):
            return

        if self.watch_file and Path(path).name != self.watch_file:
            return

        try:
            rel_path = Path(path).relative_to(self.service.watch_path)
        except ValueError:
            rel_path = Path(path).name

        print(f"[#35aaf3]WATCHER[reset]:  {action} {escape(str(rel_path))}")
        # Debounce in the worker. Dropping rapid writes here can lose a final edit.
        with self.service.changes_lock:
            self.service.changed_files.add(path)
            self.service.rebuild_event.set()

    def on_created(self, event):
        self.trigger("Created", event.src_path)

    def on_deleted(self, event):
        self.trigger("Deleted", event.src_path)

    def on_modified(self, event):
        if not event.is_directory:
            self.trigger("Changed", event.src_path)

    def on_moved(self, event):
        self.trigger("Moved", event.src_path)
        self.trigger("Moved", event.dest_path)


class RhombusPreviewService:
    def __init__(
        self,
        watch_path: Path | None,
        items: list[PreviewItem],
        *,
        loader: Loader | None = None,
        allow_origins: Iterable[str] = (),
    ):
        self.watch_path = watch_path
        if isinstance(items, _DatapackResources) and watch_path is not None and loader is None:
            items, loader = [], items.load
        self.items = items
        self.loader = loader
        # Start each server with a fresh, JS-safe epoch so a restart is observable.
        self._snapshot = _Snapshot(time.time_ns() // 1_000, [])
        self.changed_files: set[str] = set()
        self.changes_lock = threading.Lock()

        self.rebuild_event = threading.Event()
        self.shutdown_event = threading.Event()
        self.compile_lock = threading.Lock()

        self.observer: BaseObserver | None = None

        @contextlib.asynccontextmanager
        async def lifespan(app: fastapi.FastAPI):
            self.startup()
            try:
                yield
            finally:
                self.shutdown()

        self.app = fastapi.FastAPI(lifespan=lifespan)

        if allow_origins:
            self.app.add_middleware(CORSMiddleware, allow_origins=list(allow_origins))

        self._setup_routes()

    def _setup_routes(self):
        self.app.add_api_route("/data", self._data_response, methods=["GET"])
        self.app.add_api_route("/events", self.get_events, methods=["GET"])

        dist_dir = importlib.resources.files("rhombus.preview").joinpath("dist")
        if dist_dir.is_dir():
            self.app.mount("/", StaticFiles(directory=dist_dir, html=True), name="frontend")

    def _build_files(self) -> list[dict]:
        files: dict[tuple[str, str], dict] = {}

        def add(identifier: str, file: BeetFile):
            try:
                entry = _encode_file(identifier, file)
            except Exception as exc:
                raise ValueError(f"Could not read '{identifier}': {exc}") from exc
            key = (entry["registry"], identifier)
            if key in files and files[key] != entry:
                raise ValueError(f"Conflicting definitions for {key}")
            files[key] = entry

        items = self.items if self.loader is None else [*self.items, *self.loader()]
        for entry in items:
            if isinstance(entry, RhombusObject):
                for name, file in entry.compile():
                    add(name, file)
                continue

            identifier, item = entry
            if isinstance(item, RhombusObject):
                for name, file in item.compile(identifier):
                    add(name, file)
            elif isinstance(item, DatapackNode):
                for node in item.inscribed_toplevel_nodes:
                    if node is not item:
                        add(node.identifier, node.fileclass(node.serialize_toplevel()))
                add(identifier, item.fileclass(item.serialize_toplevel()))
            else:
                add(identifier, item)

        return [files[key] for key in sorted(files)]

    def _publish_error(self, message: str):
        print(f"[red]Preview rebuild failed:[/red] {escape(message)}")
        current = self._snapshot
        self._snapshot = _Snapshot(current.revision + 1, current.files, message)

    def rebuild_all(self):
        with self.compile_lock:
            try:
                self._snapshot = _Snapshot(self._snapshot.revision + 1, self._build_files())
            except Exception as exc:
                self._publish_error(str(exc) or type(exc).__name__)

    def rebuild_worker(self):
        """
        Wait for changes and then perform the calculation.
        A short debounce phase to prevent every single file operation from immediately
        triggering a full rebuild.
        """
        while not self.shutdown_event.is_set():
            self.rebuild_event.wait()

            if self.shutdown_event.is_set():
                break

            while not self.shutdown_event.is_set():
                self.rebuild_event.clear()
                if not self.rebuild_event.wait(0.15):
                    break
            if self.shutdown_event.is_set():
                break

            with self.changes_lock:
                changed, self.changed_files = self.changed_files, set()
                self.rebuild_event.clear()

            py_files = [f for f in changed if f.endswith(".py")]
            if py_files and self.loader is None:
                print(
                    "[#553bd9]SERVICE[reset]:  Checking syntax before reloading modules..."
                )
                syntax_errors: list[str] = []
                for py_file in py_files:
                    if not os.path.isfile(py_file):
                        continue
                    try:
                        source = Path(py_file).read_text(encoding="utf-8")
                        ast.parse(source, filename=py_file)
                    except SyntaxError as exc:
                        loc = f"{exc.filename}:{exc.lineno}" if exc.lineno is not None else py_file
                        syntax_errors.append(f"{loc}: {exc.msg}")
                    except (OSError, UnicodeDecodeError) as exc:
                        syntax_errors.append(f"{py_file}: {exc}")

                if syntax_errors:
                    err_msg = "\n".join(syntax_errors)
                    with self.compile_lock:
                        self._publish_error(f"Failed to reload Python modules:\n{err_msg}")
                    continue

                print(
                    "[#553bd9]SERVICE[reset]:  Restarting process to reload modules..."
                )
                if self.observer is not None:
                    self.observer.stop()
                os._exit(42)

            self.rebuild_all()

    def start_watcher(self, path: Path):
        observer = Observer()
        if path.is_file():
            observer.schedule(
                RhombusFilewatcher(self, watch_file=path.name),
                str(path.parent),
                recursive=False,
            )
        else:
            observer.schedule(RhombusFilewatcher(self), str(path), recursive=True)
        observer.start()
        self.observer = observer
        return observer

    def startup(self):
        if self.watch_path is not None:
            self.start_watcher(self.watch_path)
            print(
                f"[#553bd9]SERVICE[reset]:  Preview service is now watching {self.watch_path}"
            )
        else:
            print(
                "[#553bd9]SERVICE[reset]:  Preview service started (no file watching)"
            )
        sys.stdout.write("\033]0;Rhombus Preview Service\007")
        sys.stdout.flush()

        ctx = contextvars.copy_context()
        thread = threading.Thread(target=ctx.run, args=(self.rebuild_worker,), daemon=True)
        thread.start()

        self.rebuild_all()

    def shutdown(self):
        self.shutdown_event.set()
        self.rebuild_event.set()

        if self.observer is not None:
            self.observer.stop()
            self.observer.join()

    # ======// Endpoints //=======================================================================//

    def get_data(self) -> dict[str, Any]:
        return json.loads(self._snapshot.body)

    async def _data_response(self):
        return Response(
            self._snapshot.body, media_type="application/json", headers={"Cache-Control": "no-store"}
        )

    async def get_events(self, request: fastapi.Request):
        async def event_generator():
            yield "retry: 500\n"
            last_sent = None
            while not self.shutdown_event.is_set():
                if await request.is_disconnected():
                    break
                revision = self._snapshot.revision
                if revision != last_sent:
                    last_sent = revision
                    yield f"id: {revision}\ndata: update\n\n"
                await asyncio.sleep(0.2)

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )


def serve(
    *items: PreviewItem,
    watch_path: str | Path | None = Path.cwd(),
    loader: Loader | None = None,
    allow_origins: Iterable[str] = (),
    **uvicorn_args: Any,
) -> None:
    """Starts the Rhombus Preview service ASGI application.
    
    **WARNING**: The Rhombus Preview is still experimental.

    The Preview service includes the frontend and a file-watching backend.
    One can be used without the other or with another instance of the other.

    Pass `loader` to read additional resources on startup and each rebuild.
    By default the frontend uses the same origin. Set `allow_origins` to opt
    in to cross-origin requests from specific development servers.
    """
    if os.environ.get("RHOMBUS_CHECK_ONLY") == "1":
        return

    if not os.environ.get("RHOMBUS_SUPERVISOR_MODE"):
        import subprocess

        env = os.environ.copy()
        env["RHOMBUS_SUPERVISOR_MODE"] = "1"
        while True:
            proc = subprocess.Popen(_get_relaunch_cmd(), env=env)
            try:
                while proc.poll() is None:
                    time.sleep(0.1)
            except KeyboardInterrupt:
                proc.terminate()
                proc.wait()
                sys.exit(0)
            if proc.returncode == 42:
                continue
            sys.exit(proc.returncode)

    preview_service = RhombusPreviewService(
        watch_path=Path(watch_path) if watch_path is not None else None,
        items=list(items),
        loader=loader,
        allow_origins=allow_origins,
    )

    default_args = dict(host="127.0.0.1", port=8000, access_log=False)

    uvicorn.run(preview_service.app, **default_args | uvicorn_args)


def resources_from_datapack(
    dp: beet.DataPack | Path | str,
    *,
    overlays: list[str] | None = None,
    additional_registries: Iterable[type[BeetFile]] = (),
) -> list[tuple[str, BeetFile]]:
    """Gathers worldgen related resources from a datapack.
    To watch an already compiled pack, use
    `serve(loader=lambda: resources_from_datapack(path), watch_path=path)`.

    By default, `density_function`, `noise` and `noise_settings` are included.
    More registries can be extracted by providing an adequate Beet file class
    in `additional_registries`.
    """
    additional_registries = set(additional_registries) | {
        beet_worldgen.WorldgenDensityFunction,
        beet_worldgen.WorldgenNoiseSettings,
        beet_worldgen.WorldgenNoise,
    }

    if isinstance(dp, (str, Path)):
        def load():
            return resources_from_datapack(
                beet.DataPack(path=dp, extend_namespace=additional_registries),
                overlays=overlays,
                additional_registries=additional_registries,
            )

        return _DatapackResources(load)

    files_dict: dict[tuple[type[BeetFile], str], BeetFile] = {}

    for typ in additional_registries:
        for id in list(dp[typ]):
            files_dict[(typ, id)] = dp[typ][id]

    if overlays:
        for overlay_name in overlays:
            overlay_dp = dp.overlays.get(overlay_name)
            if overlay_dp:
                for typ in additional_registries:
                    for id in list(overlay_dp[typ]):
                        files_dict[(typ, id)] = overlay_dp[typ][id]
            else:
                raise KeyError(f"Overlay '{overlay_name}' not found in datapack.")

    return [(id, file) for (typ, id), file in files_dict.items()]

