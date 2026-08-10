"""Run a command with the package venv Python (used by npm scripts)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from venv_python import require_venv_python


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("usage: run_venv.py <script-or-args...>")
    py = require_venv_python()
    raise SystemExit(subprocess.call([str(py), *sys.argv[1:]]))


if __name__ == "__main__":
    main()
