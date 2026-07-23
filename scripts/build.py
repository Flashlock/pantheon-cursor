from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import subprocess
import sys
from pathlib import Path


PACKAGE_ROOT = Path(__file__).resolve().parents[1]
BACKEND_SRC = PACKAGE_ROOT / "backend" / "src"
FRONTEND = PACKAGE_ROOT / "frontend"
DOCS_OPENAPI = PACKAGE_ROOT / "docs" / "openapi.json"
BIN_BINARY = PACKAGE_ROOT / "bin" / "pantheon-cursor.exe"


def run(command: list[str]) -> None:
    print(f"+ {subprocess.list2cmdline(command)}", flush=True)
    completed = subprocess.run(command, cwd=PACKAGE_ROOT, check=False)
    if completed.returncode:
        raise SystemExit(completed.returncode)


def executable(name: str) -> str:
    found = shutil.which(name)
    if found is None:
        raise SystemExit(f"Required executable not found: {name}")
    return found


def validate_openapi() -> None:
    with DOCS_OPENAPI.open(encoding="utf-8") as stream:
        documented = json.load(stream)
    if documented.get("openapi") != "3.0.3":
        raise SystemExit("docs/openapi.json must declare OpenAPI 3.0.3")

    sys.path.insert(0, str(BACKEND_SRC))
    try:
        from pantheon_cursor.app import create_app
        from pantheon_cursor.config import Settings

        validation_app = create_app(
            Settings(
                instance_id="openapi-validation",
                instance_nickname="",
                agent_id="com.pantheon.cursor",
                proxy_secret="openapi-validation",
                workspace=PACKAGE_ROOT,
                data_dir=PACKAGE_ROOT / "build" / "openapi-validation",
                cursor_argv=(sys.executable,),
                port=8787,
                hub_url=None,
                hub_token=None,
            )
        )
        generated = validation_app.openapi()
        asyncio.run(validation_app.state.hub.close())
    finally:
        sys.path.pop(0)

    verbs = {"delete", "get", "head", "options", "patch", "post", "put", "trace"}
    documented_operations = {
        (path, verb)
        for path, item in documented.get("paths", {}).items()
        for verb in item
        if verb in verbs
    }
    generated_operations = {
        (path, verb)
        for path, item in generated.get("paths", {}).items()
        for verb in item
        if verb in verbs
    }
    if documented_operations != generated_operations:
        missing = sorted(generated_operations - documented_operations)
        stale = sorted(documented_operations - generated_operations)
        raise SystemExit(
            "OpenAPI route mismatch"
            f"\n  missing from docs: {missing}"
            f"\n  absent from backend: {stale}"
        )
    print(f"Validated {len(documented_operations)} documented OpenAPI operations.", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("release", "dev"))
    args = parser.parse_args()

    npm = executable("npm.cmd" if sys.platform == "win32" else "npm")
    frontend_script = "build" if args.mode == "release" else "build:dev"
    run([npm, "--prefix", str(FRONTEND), "run", frontend_script])

    if args.mode == "release":
        run([sys.executable, "-m", "pytest", "backend"])
        validate_openapi()

    spec = "pantheon-cursor-release.spec" if args.mode == "release" else "pantheon-cursor-dev.spec"
    run([sys.executable, "-m", "PyInstaller", spec, "--noconfirm"])
    dist_binary = PACKAGE_ROOT / "dist" / f"pantheon-cursor-{args.mode}.exe"
    BIN_BINARY.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(dist_binary, BIN_BINARY)
    print(f"Installed {BIN_BINARY}", flush=True)


if __name__ == "__main__":
    main()
