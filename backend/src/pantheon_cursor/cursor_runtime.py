"""Workspace-sandboxed Cursor agent CLI: seed, materialize, argv resolution.

Hard boundary: never discover PATH / LOCALAPPDATA / global Cursor installs.
Install root is always ``{WORKSPACE}/bin/cursor-agent``.
Materialize only via explicit install — never on boot resolve.

Windows seed shape: ``node.exe`` + ``index.js``.
Linux seed shape: ``cursor-agent`` executable.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path


SEED_MARKER = ".pantheon-cursor-seed"
RELATIVE_AGENT_DIR = Path("bin") / "cursor-agent"


def package_root_from_env(env: dict[str, str] | None = None) -> Path | None:
    source = dict(os.environ if env is None else env)
    configured = source.get("PANTHEON_AGENT_PACKAGE_ROOT", "").strip()
    if configured:
        root = Path(configured).expanduser().resolve()
        if root.is_dir():
            return root
        return None

    if getattr(sys, "frozen", False):
        executable_dir = Path(sys.executable).resolve().parent
        candidates = (executable_dir.parent, executable_dir)
    else:
        # backend/src/pantheon_cursor/cursor_runtime.py -> package root
        candidates = (Path(__file__).resolve().parents[3],)

    for candidate in candidates:
        if (candidate / "docs").is_dir() or (candidate / "manifest.json").is_file():
            return candidate
    return None


def workspace_agent_dir(workspace: Path) -> Path:
    return workspace / RELATIVE_AGENT_DIR


def package_seed_dir(root: Path | None) -> Path | None:
    if root is None:
        return None
    seed = root / RELATIVE_AGENT_DIR
    return seed if seed.is_dir() else None


def node_pair(directory: Path) -> tuple[str, ...] | None:
    """Windows Cursor agent layout: node.exe + index.js."""
    node = directory / "node.exe"
    for script in (directory / "index.js", directory / "dist" / "index.js"):
        if node.is_file() and script.is_file():
            return (str(node.resolve()), str(script.resolve()))
    return None


def linux_agent_argv(directory: Path) -> tuple[str, ...] | None:
    """Linux Cursor agent layout: native ``cursor-agent`` binary."""
    agent = directory / "cursor-agent"
    if agent.is_file() and os.access(agent, os.X_OK):
        return (str(agent.resolve()),)
    # Allow non-executable bit during tests / pre-chmod; still require file.
    if agent.is_file() and sys.platform != "win32":
        return (str(agent.resolve()),)
    return None


def runtime_argv(directory: Path) -> tuple[str, ...] | None:
    if sys.platform == "win32":
        return node_pair(directory)
    return linux_agent_argv(directory)


def is_valid_runtime(directory: Path) -> bool:
    return runtime_argv(directory) is not None


def read_seed_marker(directory: Path) -> str:
    marker = directory / SEED_MARKER
    if not marker.is_file():
        return ""
    return marker.read_text(encoding="utf-8").strip()


def materialize_cursor_agent(workspace: Path, *, package_root: Path | None) -> Path | None:
    """Copy package seed into ``{workspace}/bin/cursor-agent`` (explicit install only)."""
    target = workspace_agent_dir(workspace)
    seed = package_seed_dir(package_root)

    if seed is not None and is_valid_runtime(seed):
        seed_id = read_seed_marker(seed) or "seed"
        target_id = read_seed_marker(target) if target.is_dir() else ""
        needs_copy = not is_valid_runtime(target) or target_id != seed_id
        if needs_copy:
            if target.exists():
                shutil.rmtree(target)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(seed, target)
            if not (target / SEED_MARKER).is_file():
                (target / SEED_MARKER).write_text(seed_id + "\n", encoding="utf-8")
            if sys.platform != "win32":
                agent = target / "cursor-agent"
                if agent.is_file():
                    mode = agent.stat().st_mode
                    os.chmod(agent, mode | 0o111)

    if is_valid_runtime(target):
        return target
    return None


def resolve_cursor_argv(
    workspace: Path,
    env: dict[str, str] | None = None,
    *,
    package_root: Path | None = None,
) -> tuple[str, ...]:
    """Resolve ACP argv under WORKSPACE only. Does not materialize.

    ``env`` and ``package_root`` are accepted for call-site compatibility; argv
    is never taken from PATH, LOCALAPPDATA, or CURSOR_AGENT_CLI.
    """
    _ = (env, package_root)
    pair = runtime_argv(workspace_agent_dir(workspace))
    return pair or ()


def plans_dir_for_workspace(workspace: Path) -> Path:
    return workspace / ".cursor" / "plans"
