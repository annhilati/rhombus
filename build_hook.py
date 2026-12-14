import json
from pathlib import Path
from hatchling.builders.hooks.plugin.interface import BuildHookInterface
import subprocess
import urllib.error
import urllib.request


_MISODE_VERSIONS_URL = "https://raw.githubusercontent.com/misode/mcmeta/summary/versions/data.json"


def _refresh_mc_versions_snapshot(target_path: Path) -> None:
    try:
        with urllib.request.urlopen(_MISODE_VERSIONS_URL, timeout=10) as resp:
            data = json.load(resp)
        compact = [
            {
                "id": v["id"],
                "data_pack_version": v["data_pack_version"],
                **({"data_pack_version_minor": v["data_pack_version_minor"]} if "data_pack_version_minor" in v else {}),
            }
            for v in data
            if "data_pack_version" in v
        ]
        target_path.write_text(json.dumps(compact, indent=2) + "\n", encoding="utf-8")
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        print(f"Warning: Could not refresh mc_versions.json ({exc}); keeping existing snapshot.")


class CustomBuildHook(BuildHookInterface):
    def initialize(self, version: str, build_data: dict[str]):
        """
        Refreshes the bundled Minecraft version snapshot (if online) and runs the npm
        install and build commands for the frontend before the python build process begins.
        """
        _refresh_mc_versions_snapshot(Path(__file__).parent / "rhombus" / "core" / "mc_versions.json")

        frontend = Path(__file__).parent / "rhombus-preview"
        subprocess.run("npm install", cwd=frontend, shell=True, check=True)
        subprocess.run("npm run build", cwd=frontend, shell=True, check=True)
