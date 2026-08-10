from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+([.-].+)?$")


def write_json_version(path: Path, version: str) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    data["version"] = version
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def write_pyproject_version(path: Path, version: str) -> None:
    text = path.read_text(encoding="utf-8")
    updated, count = re.subn(
        r'(?m)^version\s*=\s*"[^"]*"',
        f'version = "{version}"',
        text,
        count=1,
    )
    if count != 1:
        raise SystemExit(f"Could not update version in {path}")
    path.write_text(updated, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync package versions for a release.")
    parser.add_argument("version", help="Semver without leading v (e.g. 0.1.0)")
    args = parser.parse_args()
    version = args.version.removeprefix("v")
    if not SEMVER_RE.match(version):
        raise SystemExit(f"Invalid semver: {args.version}")

    write_json_version(ROOT / "manifest.json", version)
    linux_manifest = ROOT / "manifest.linux.json"
    if linux_manifest.is_file():
        write_json_version(linux_manifest, version)
    write_json_version(ROOT / "package.json", version)
    write_json_version(ROOT / "frontend" / "package.json", version)
    write_pyproject_version(ROOT / "backend" / "pyproject.toml", version)
    print(f"Set version to {version}", flush=True)


if __name__ == "__main__":
    main()
