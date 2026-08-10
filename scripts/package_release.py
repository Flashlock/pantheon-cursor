from __future__ import annotations

import argparse
import json
import stat
import sys
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CURSOR_AGENT_DIR = ROOT / "bin" / "cursor-agent"


def hub_binary_name() -> str:
    return "pantheon-cursor.exe" if sys.platform == "win32" else "pantheon-cursor"


def platform_slug() -> str:
    return "windows-x86_64" if sys.platform == "win32" else "linux-x86_64"


def manifest_source() -> Path:
    if sys.platform == "win32":
        return ROOT / "manifest.json"
    return ROOT / "manifest.linux.json"


def _is_cursor_runtime(directory: Path) -> bool:
    if sys.platform == "win32":
        node = directory / "node.exe"
        return node.is_file() and (
            (directory / "index.js").is_file() or (directory / "dist" / "index.js").is_file()
        )
    return (directory / "cursor-agent").is_file()


def add_tree(archive: zipfile.ZipFile, directory: Path, arc_prefix: str) -> None:
    for path in sorted(directory.rglob("*")):
        if path.is_file():
            arcname = f"{arc_prefix}/{path.relative_to(directory).as_posix()}"
            # Preserve executable bit in zip Unix attributes when possible.
            info = zipfile.ZipInfo(arcname)
            info.compress_type = zipfile.ZIP_DEFLATED
            mode = path.stat().st_mode
            if mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH):
                info.create_system = 3  # Unix
                info.external_attr = (mode & 0xFFFF) << 16
            archive.writestr(info, path.read_bytes())


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Hub-installable agent zip.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "dist_release",
        help="Directory for the zip artifact",
    )
    args = parser.parse_args()

    manifest_path = manifest_source()
    binary_path = ROOT / "bin" / hub_binary_name()
    required = (
        manifest_path,
        binary_path,
        ROOT / "docs" / "openapi.json",
        ROOT / "assets" / "icon.svg",
    )
    for path in required:
        if not path.is_file():
            raise SystemExit(f"Missing required release file: {path}")

    if not CURSOR_AGENT_DIR.is_dir() or not _is_cursor_runtime(CURSOR_AGENT_DIR):
        raise SystemExit(
            f"Missing bundled Cursor agent at {CURSOR_AGENT_DIR} "
            "(run: python scripts/vendor_cursor_agent.py)"
        )

    mfe_dir = ROOT / "dist_mfe"
    if not mfe_dir.is_dir() or not (mfe_dir / "index.html").is_file():
        raise SystemExit(f"Missing MFE output at {mfe_dir}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    version = manifest.get("version")
    if not isinstance(version, str) or not version:
        raise SystemExit(f"{manifest_path.name} is missing a version")

    # Static single-OS package: linux build ships linux-only manifest as manifest.json.
    args.output_dir.mkdir(parents=True, exist_ok=True)
    zip_path = args.output_dir / f"pantheon-cursor-{version}-{platform_slug()}.zip"
    if zip_path.exists():
        zip_path.unlink()

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.write(manifest_path, "manifest.json")
        # Prefer ZipInfo with +x for the Hub binary on Linux.
        if sys.platform != "win32":
            info = zipfile.ZipInfo(f"bin/{hub_binary_name()}")
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = (0o755 & 0xFFFF) << 16
            archive.writestr(info, binary_path.read_bytes())
        else:
            archive.write(binary_path, f"bin/{hub_binary_name()}")
        add_tree(archive, CURSOR_AGENT_DIR, "bin/cursor-agent")
        archive.write(ROOT / "docs" / "openapi.json", "docs/openapi.json")
        archive.write(ROOT / "assets" / "icon.svg", "assets/icon.svg")
        add_tree(archive, mfe_dir, "dist_mfe")

    print(f"Wrote {zip_path}", flush=True)


if __name__ == "__main__":
    main()
