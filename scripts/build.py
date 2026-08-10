from __future__ import annotations

import argparse
import asyncio
import os
import shutil
import subprocess
import sys
from pathlib import Path


PACKAGE_ROOT = Path(__file__).resolve().parents[1]
BACKEND_SRC = PACKAGE_ROOT / "backend" / "src"
FRONTEND = PACKAGE_ROOT / "frontend"


def hub_binary_name() -> str:
    return "pantheon-cursor.exe" if sys.platform == "win32" else "pantheon-cursor"


def hub_binary_path() -> Path:
    return PACKAGE_ROOT / "bin" / hub_binary_name()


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


def generate_openapi() -> None:
    sys.path.insert(0, str(BACKEND_SRC))
    try:
        from pantheon_cursor.app import create_app
        from pantheon_cursor.config import Settings

        app = create_app(
            Settings(
                instance_id="openapi-generation",
                instance_nickname="",
                agent_id="com.pantheon.cursor",
                proxy_secret="openapi-generation",
                workspace=PACKAGE_ROOT,
                data_dir=PACKAGE_ROOT / "build" / "openapi-generation",
                cursor_argv=(sys.executable,),
                port=8787,
                hub_url=None,
                hub_token=None,
            )
        )
        asyncio.run(app.state.hub.close())
    finally:
        sys.path.pop(0)

    openapi_path = PACKAGE_ROOT / "docs" / "openapi.json"
    if not openapi_path.is_file():
        raise SystemExit(f"OpenAPI file was not written: {openapi_path}")
    print(f"Generated {openapi_path}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("release", "dev"))
    args = parser.parse_args()

    npm = executable("npm.cmd" if sys.platform == "win32" else "npm")
    frontend_script = "build" if args.mode == "release" else "build:dev"
    run([npm, "--prefix", str(FRONTEND), "run", frontend_script])

    if args.mode == "release":
        run([sys.executable, "-m", "pytest", "backend"])
        seed = PACKAGE_ROOT / "bin" / "cursor-agent"
        if sys.platform == "win32":
            ok = (seed / "node.exe").is_file() and (
                (seed / "index.js").is_file() or (seed / "dist" / "index.js").is_file()
            )
        else:
            ok = (seed / "cursor-agent").is_file()
        if not ok:
            print(
                "warning: bin/cursor-agent seed missing; "
                "run python scripts/vendor_cursor_agent.py before packaging",
                flush=True,
            )

    generate_openapi()

    spec = "pantheon-cursor-release.spec" if args.mode == "release" else "pantheon-cursor-dev.spec"
    run([sys.executable, "-m", "PyInstaller", spec, "--noconfirm"])
    dist_name = f"pantheon-cursor-{args.mode}"
    if sys.platform == "win32":
        dist_binary = PACKAGE_ROOT / "dist" / f"{dist_name}.exe"
    else:
        dist_binary = PACKAGE_ROOT / "dist" / dist_name
    if not dist_binary.is_file():
        raise SystemExit(f"PyInstaller output missing: {dist_binary}")

    dest = hub_binary_path()
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(dist_binary, dest)
    if sys.platform != "win32":
        os.chmod(dest, dest.stat().st_mode | 0o111)
    print(f"Installed {dest}", flush=True)


if __name__ == "__main__":
    main()
