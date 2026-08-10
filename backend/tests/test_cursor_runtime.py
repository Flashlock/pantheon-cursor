from __future__ import annotations

import os
import sys
from pathlib import Path

from pantheon_cursor.cursor_runtime import (
    SEED_MARKER,
    materialize_cursor_agent,
    resolve_cursor_argv,
    runtime_argv,
    workspace_agent_dir,
)


def _write_runtime(directory: Path, *, marker: str = "v1") -> None:
    directory.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        (directory / "node.exe").write_bytes(b"MZ")
        (directory / "index.js").write_text("console.log('ok')\n", encoding="utf-8")
    else:
        agent = directory / "cursor-agent"
        agent.write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
        os.chmod(agent, 0o755)
    (directory / SEED_MARKER).write_text(marker + "\n", encoding="utf-8")


def test_materialize_copies_seed_into_workspace(tmp_path: Path) -> None:
    package = tmp_path / "package"
    seed = package / "bin" / "cursor-agent"
    _write_runtime(seed, marker="seed-a")
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    target = materialize_cursor_agent(workspace, package_root=package)
    assert target is not None
    assert target == workspace_agent_dir(workspace)
    assert runtime_argv(target) is not None
    assert (target / SEED_MARKER).read_text(encoding="utf-8").strip() == "seed-a"


def test_materialize_refreshes_when_seed_marker_changes(tmp_path: Path) -> None:
    package = tmp_path / "package"
    seed = package / "bin" / "cursor-agent"
    _write_runtime(seed, marker="old")
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    materialize_cursor_agent(workspace, package_root=package)

    if sys.platform == "win32":
        (seed / "index.js").write_text("// updated\n", encoding="utf-8")
    else:
        (seed / "cursor-agent").write_text("#!/bin/sh\necho updated\n", encoding="utf-8")
        os.chmod(seed / "cursor-agent", 0o755)
    (seed / SEED_MARKER).write_text("new\n", encoding="utf-8")
    materialize_cursor_agent(workspace, package_root=package)
    assert (workspace_agent_dir(workspace) / SEED_MARKER).read_text(
        encoding="utf-8"
    ).strip() == "new"


def test_resolve_argv_does_not_materialize(tmp_path: Path) -> None:
    package = tmp_path / "package"
    _write_runtime(package / "bin" / "cursor-agent", marker="v1")
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    decoy = tmp_path / "AppData" / "cursor-agent"
    _write_runtime(decoy, marker="global")

    assert resolve_cursor_argv(workspace, {}, package_root=package) == ()
    assert not workspace_agent_dir(workspace).exists()


def test_resolve_argv_workspace_only_when_installed(tmp_path: Path) -> None:
    package = tmp_path / "package"
    _write_runtime(package / "bin" / "cursor-agent", marker="v1")
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    materialize_cursor_agent(workspace, package_root=package)
    decoy = tmp_path / "AppData" / "cursor-agent"
    _write_runtime(decoy, marker="global")

    argv = resolve_cursor_argv(workspace, {"CURSOR_AGENT_CLI": str(decoy / "cursor-agent")})
    assert len(argv) >= 1
    assert Path(argv[0]).resolve().is_relative_to(workspace_agent_dir(workspace).resolve())
    assert Path(argv[0]).resolve() != (decoy / ("node.exe" if sys.platform == "win32" else "cursor-agent")).resolve()


def test_resolve_argv_empty_when_missing(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    assert resolve_cursor_argv(workspace, {}, package_root=None) == ()
