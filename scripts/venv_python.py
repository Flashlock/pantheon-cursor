"""Resolve the package venv interpreter (Windows Scripts vs POSIX bin)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def venv_python(root: Path = ROOT) -> Path:
    if sys.platform == "win32":
        return root / ".venv" / "Scripts" / "python.exe"
    return root / ".venv" / "bin" / "python"


def require_venv_python(root: Path = ROOT) -> Path:
    path = venv_python(root)
    if not path.is_file():
        raise SystemExit(f"Missing venv at {path}; run: npm run setup")
    return path
