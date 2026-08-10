from __future__ import annotations

import subprocess
import sys
import venv
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from venv_python import venv_python

ROOT = Path(__file__).resolve().parents[1]


def run(*args: str) -> None:
    completed = subprocess.run(args, cwd=ROOT, check=False)
    if completed.returncode:
        raise SystemExit(completed.returncode)


def main() -> None:
    python = venv_python(ROOT)
    if not python.is_file():
        venv.EnvBuilder(with_pip=True).create(ROOT / ".venv")
    run(str(python), "-m", "pip", "install", "--upgrade", "pip")
    run(str(python), "-m", "pip", "install", "-r", "requirements.txt")
    npm = "npm.cmd" if sys.platform == "win32" else "npm"
    run(npm, "--prefix", "frontend", "install")


if __name__ == "__main__":
    main()
