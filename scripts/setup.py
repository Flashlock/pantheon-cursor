from __future__ import annotations

import subprocess
import sys
import venv
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"


def run(*args: str) -> None:
    completed = subprocess.run(args, cwd=ROOT, check=False)
    if completed.returncode:
        raise SystemExit(completed.returncode)


def main() -> None:
    if not PYTHON.is_file():
        venv.EnvBuilder(with_pip=True).create(ROOT / ".venv")
    run(str(PYTHON), "-m", "pip", "install", "--upgrade", "pip")
    run(str(PYTHON), "-m", "pip", "install", "-r", "requirements.txt")
    npm = "npm.cmd" if sys.platform == "win32" else "npm"
    run(npm, "--prefix", "frontend", "install")


if __name__ == "__main__":
    main()
