"""Copy a Cursor agent CLI tree into bin/cursor-agent for release / local seeds.

Usage:
  python scripts/vendor_cursor_agent.py
  python scripts/vendor_cursor_agent.py --source /path/to/version-dir

Windows default: newest %LOCALAPPDATA%/cursor-agent/versions/* (node.exe + index.js).
Linux default: newest ~/.local/share/cursor-agent/versions/* (cursor-agent binary).
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path


PACKAGE_ROOT = Path(__file__).resolve().parents[1]
DEST = PACKAGE_ROOT / "bin" / "cursor-agent"
SEED_MARKER = ".pantheon-cursor-seed"


def _is_windows_runtime(directory: Path) -> bool:
    node = directory / "node.exe"
    return node.is_file() and (
        (directory / "index.js").is_file() or (directory / "dist" / "index.js").is_file()
    )


def _is_linux_runtime(directory: Path) -> bool:
    return (directory / "cursor-agent").is_file()


def _is_runtime(directory: Path) -> bool:
    if sys.platform == "win32":
        return _is_windows_runtime(directory)
    return _is_linux_runtime(directory)


def _resolve_source(explicit: str | None) -> tuple[Path, str]:
    if explicit:
        path = Path(explicit).expanduser().resolve()
        if _is_runtime(path):
            return path, path.name
        versions = path / "versions"
        if versions.is_dir():
            resolved = _newest_version(versions)
            if resolved is not None:
                return resolved
        need = "node.exe + index.js" if sys.platform == "win32" else "cursor-agent"
        raise SystemExit(f"Source is not a Cursor agent runtime (need {need}): {path}")

    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA", "").strip()
        if not local:
            profile = os.environ.get("USERPROFILE", "").strip()
            local = str(Path(profile) / "AppData" / "Local") if profile else ""
        if not local:
            raise SystemExit(
                "No --source given and LOCALAPPDATA/USERPROFILE unavailable. "
                "Pass --source to a Cursor agent version directory."
            )
        versions = Path(local) / "cursor-agent" / "versions"
    else:
        xdg = os.environ.get("XDG_DATA_HOME", "").strip()
        base = Path(xdg) if xdg else Path.home() / ".local" / "share"
        versions = base / "cursor-agent" / "versions"

    if not versions.is_dir():
        raise SystemExit(
            f"No Cursor agent versions at {versions}. "
            "Install the CLI or pass --source."
        )
    resolved = _newest_version(versions)
    if resolved is None:
        raise SystemExit(f"No valid Cursor agent runtime under {versions}")
    return resolved


def _newest_version(versions: Path) -> tuple[Path, str] | None:
    candidates: list[Path] = []
    for child in versions.iterdir():
        if child.is_dir() and _is_runtime(child):
            candidates.append(child)
    if not candidates:
        return None
    newest = sorted(candidates, key=lambda p: p.name, reverse=True)[0]
    return newest, newest.name


def vendor(source: Path, version_id: str, dest: Path = DEST) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source, dest)
    if not _is_runtime(dest):
        need = "node.exe + index.js" if sys.platform == "win32" else "cursor-agent"
        raise SystemExit(f"Vendored tree missing {need}: {dest}")
    if sys.platform != "win32":
        agent = dest / "cursor-agent"
        if agent.is_file():
            mode = agent.stat().st_mode
            os.chmod(agent, mode | 0o111)
    (dest / SEED_MARKER).write_text(version_id.strip() + "\n", encoding="utf-8")
    print(f"Vendored Cursor agent {version_id} -> {dest}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Vendor Cursor agent CLI into bin/cursor-agent.")
    parser.add_argument(
        "--source",
        default=os.environ.get("CURSOR_AGENT_SOURCE", "").strip() or None,
        help="Runtime directory or cursor-agent root with versions/",
    )
    args = parser.parse_args()
    source, version_id = _resolve_source(args.source)
    vendor(source, version_id)


if __name__ == "__main__":
    main()
