from pathlib import Path
import shutil
import subprocess

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class CustomBuildHook(BuildHookInterface):
    def initialize(self, version: str, build_data: dict[str, object]) -> None:
        """Bundle the preview once, including when building a wheel via an sdist."""
        root = Path(self.root)
        assets = root / "rhombus" / "preview" / "dist"

        # Only a source distribution has PKG-INFO. Always rebuild in a
        # checkout, where dist may predate the current frontend sources.
        if self.target_name == "wheel" and (root / "PKG-INFO").is_file():
            self._check_assets(assets)
            return

        frontend = root / "rhombus-preview"
        npm = shutil.which("npm")
        if not npm:
            raise RuntimeError(
                "Building the preview from source requires Node.js and npm"
            )
        subprocess.run(
            [npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund"],
            cwd=frontend,
            check=True,
        )
        subprocess.run([npm, "run", "build"], cwd=frontend, check=True)
        self._check_assets(assets)

    @staticmethod
    def _check_assets(assets: Path) -> None:
        index = assets / "index.html"
        scripts = (assets / "assets").glob("*.js")
        if not index.is_file() or not any(script.is_file() for script in scripts):
            raise RuntimeError("Missing compiled preview in rhombus/preview/dist")
