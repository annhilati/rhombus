---
title: Frontend Reference
icon: lucide/ethernet-port
---

# Preview endpoints

The browser reads two endpoints from the origin serving the preview. The sidebar can select another backend. For local frontend development, set `VITE_PREVIEW_ENDPOINT` to the backend URL when starting Vite and allow the frontend's exact origin on the server.

```sh
rhombus preview ./pack --allow-origin http://localhost:5173
```

By default the Python server does not allow cross-origin reads. Repeat `--allow-origin` for additional origins. The frontend does not need cross-origin credentials.

## GET /data

Return a single JSON snapshot of the latest completed rebuild. The Python server encodes the response once per revision and uses `Cache-Control: no-store`.

```json
{
  "revision": 42,
  "last_change": 1798302171.42,
  "last_error": null,
  "stale": false,
  "latest_data": [
    {
      "registry": "worldgen/density_function",
      "id": "demo:example",
      "content": "{\"type\":\"minecraft:add\",\"left\":1,\"right\":2}",
      "language": "json"
    }
  ]
}
```

- `revision` is a monotonically increasing, JavaScript-safe integer. Advance it once per completed rebuild, including failures. Keep it increasing across restarts so reconnecting clients can detect a new server.
- `last_change` records the completion time in seconds since the Unix epoch.
- `latest_data` is an array of files. The pair of registry path and namespaced ID identifies a file. Include its language and content. JSON content can be an encoded string or an already parsed value.
- On failure, return the previous successful files, set `stale` to `true` and include the reason in `last_error`. If no build has succeeded yet, return an empty array. A successful build clears the error.

## GET /events

Return `text/event-stream`. Send an event on connection and after publishing each new snapshot. Put the same revision in the SSE `id` and terminate each message with a blank line.

```text
id: 42
data: update

```

The browser requests the initial snapshot and subscribes to the stream. It skips notifications for revisions it has already loaded. If several updates arrive during a request, it checks whether the response covers them before requesting another snapshot. Older backends can omit revision fields and event IDs, but the client cannot deduplicate unversioned notifications.

## Reloading a datapack

`rhombus preview PATH` reopens the pack and applies the selected overlays and extra registries on every rebuild. In Python, supply a loader to pick up additions, edits and deletions.

```python
from pathlib import Path
from rhombus import preview

path = Path("pack")
preview.serve(
    loader=lambda: preview.resources_from_datapack(path),
    watch_path=path,
)
```

The frontend registers built-in visualizers and mod density functions at build time through `src/main.tsx`. Custom backends only need to provide data and events. The browser does not download or transpile add-on scripts from the backend.
