from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

REQUIRED_FILES = (
    ROOT / "manifest.json",
    ROOT / "bin" / "pantheon-cursor.exe",
    ROOT / "docs" / "openapi.json",
    ROOT / "assets" / "icon.svg",
)

CURSOR_AGENT_DIR = ROOT / "bin" / "cursor-agent"


def _is_cursor_runtime(directory: Path) -> bool:
    node = directory / "node.exe"
    return node.is_file() and (
        (directory / "index.js").is_file() or (directory / "dist" / "index.js").is_file()
    )


def add_tree(archive: zipfile.ZipFile, directory: Path, arc_prefix: str) -> None:
    for path in sorted(directory.rglob("*")):
        if path.is_file():
            archive.write(path, f"{arc_prefix}/{path.relative_to(directory).as_posix()}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Hub-installable agent zip.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "dist_release",
        help="Directory for the zip artifact",
    )
    args = parser.parse_args()

    for path in REQUIRED_FILES:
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

    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    version = manifest.get("version")
    if not isinstance(version, str) or not version:
        raise SystemExit("manifest.json is missing a version")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    zip_path = args.output_dir / f"pantheon-cursor-{version}-windows-x86_64.zip"
    if zip_path.exists():
        zip_path.unlink()

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.write(ROOT / "manifest.json", "manifest.json")
        archive.write(ROOT / "bin" / "pantheon-cursor.exe", "bin/pantheon-cursor.exe")
        add_tree(archive, CURSOR_AGENT_DIR, "bin/cursor-agent")
        archive.write(ROOT / "docs" / "openapi.json", "docs/openapi.json")
        archive.write(ROOT / "assets" / "icon.svg", "assets/icon.svg")
        add_tree(archive, mfe_dir, "dist_mfe")

    print(f"Wrote {zip_path}", flush=True)


if __name__ == "__main__":
    main()
