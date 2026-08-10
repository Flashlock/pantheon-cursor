from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path


LOG = logging.getLogger("pantheon_cursor.dev")


def package_root() -> Path:
    configured = os.environ.get("PANTHEON_AGENT_PACKAGE_ROOT", "").strip()
    if configured:
        root = Path(configured).expanduser().resolve()
        if (root / "backend" / "src").is_dir() and (root / "frontend").is_dir():
            return root
        raise RuntimeError("PANTHEON_AGENT_PACKAGE_ROOT is not a Cursor package")

    if getattr(sys, "frozen", False):
        executable_dir = Path(sys.executable).resolve().parent
        candidates = (executable_dir.parent, executable_dir)
    else:
        candidates = (Path(__file__).resolve().parent,)
    for candidate in candidates:
        if (candidate / "backend" / "src").is_dir() and (candidate / "frontend").is_dir():
            return candidate
    raise RuntimeError("Could not locate the Cursor package root")


def command_text(command: list[str]) -> str:
    return subprocess.list2cmdline(command)


def start(command: list[str], root: Path, env: dict[str, str]) -> subprocess.Popen[bytes]:
    LOG.info("Starting: %s", command_text(command))
    return subprocess.Popen(command, cwd=root, env=env)


def stop(process: subprocess.Popen[bytes], label: str) -> None:
    if process.poll() is not None:
        return
    LOG.info("Terminating %s (pid=%s)", label, process.pid)
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        LOG.warning("%s did not terminate; killing pid=%s", label, process.pid)
        process.kill()
        process.wait()
    LOG.info("%s exit code: %s", label, process.returncode)


def source_state(root: Path) -> tuple[tuple[str, int, int], ...]:
    entries: list[tuple[str, int, int]] = []
    for path in sorted(root.rglob("*.py")):
        try:
            stat = path.stat()
        except FileNotFoundError:
            continue
        entries.append((str(path.relative_to(root)), stat.st_mtime_ns, stat.st_size))
    return tuple(entries)


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    root = package_root()
    backend_src = root / "backend" / "src"
    frontend = root / "frontend"
    if sys.platform == "win32":
        python = root / ".venv" / "Scripts" / "python.exe"
    else:
        python = root / ".venv" / "bin" / "python"
    if not python.is_file():
        raise RuntimeError(f"Development Python not found: {python}")
    npm = shutil.which("npm.cmd" if sys.platform == "win32" else "npm")
    if npm is None:
        raise RuntimeError("npm was not found on PATH")

    env = os.environ.copy()
    existing_pythonpath = env.get("PYTHONPATH")
    env["PYTHONPATH"] = (
        str(backend_src)
        if not existing_pythonpath
        else os.pathsep.join((str(backend_src), existing_pythonpath))
    )
    backend_command = [
        str(python),
        "-m",
        "pantheon_cursor",
    ]
    frontend_command = [
        npm,
        "--prefix",
        str(frontend),
        "run",
        "build:watch",
    ]

    backend = start(backend_command, root, env)
    backend_state = source_state(backend_src)
    frontend_process: subprocess.Popen[bytes] | None = None
    try:
        frontend_process = start(frontend_command, root, env)
        while True:
            backend_code = backend.poll()
            frontend_code = frontend_process.poll()
            if backend_code is not None:
                LOG.error("Backend exited unexpectedly with code %s", backend_code)
                stop(frontend_process, "frontend")
                return backend_code or 1
            if frontend_code is not None:
                LOG.error("Frontend exited unexpectedly with code %s", frontend_code)
                stop(backend, "backend")
                return frontend_code or 1
            next_state = source_state(backend_src)
            if next_state != backend_state:
                LOG.info("Backend source changed; restarting")
                stop(backend, "backend")
                backend = start(backend_command, root, env)
                backend_state = next_state
            time.sleep(0.25)
    except KeyboardInterrupt:
        LOG.info("Development launcher interrupted")
        return 130
    finally:
        stop(backend, "backend")
        if frontend_process is not None:
            stop(frontend_process, "frontend")


if __name__ == "__main__":
    raise SystemExit(main())
