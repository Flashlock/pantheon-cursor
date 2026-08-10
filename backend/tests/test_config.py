from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from pantheon_cursor.config import ConfigError, Settings
from pantheon_cursor.cursor_runtime import SEED_MARKER, workspace_agent_dir


def _pantheon_env(workspace: Path, data: Path) -> dict[str, str]:
    return {
        "PANTHEON_INSTANCE_ID": "instance",
        "PANTHEON_INSTANCE_NICKNAME": "Dev Box",
        "PANTHEON_INSTANCE_TOKEN": "token",
        "PANTHEON_PROXY_SECRET": "secret",
        "PANTHEON_HOST_URI": "pantheon+http://127.0.0.1:9999",
        "AGENT_SERVICE_PORT": "8787",
        "WORKSPACE": str(workspace),
        "PANTHEON_DATA_DIR": str(data),
    }


def _seed_package(package: Path) -> None:
    package.mkdir(parents=True, exist_ok=True)
    (package / "manifest.json").write_text("{}", encoding="utf-8")
    agent = package / "bin" / "cursor-agent"
    agent.mkdir(parents=True)
    if sys.platform == "win32":
        (agent / "node.exe").write_bytes(b"MZ")
        (agent / "index.js").write_text("ok\n", encoding="utf-8")
    else:
        cli = agent / "cursor-agent"
        cli.write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
        os.chmod(cli, 0o755)
    (agent / SEED_MARKER).write_text("test-seed\n", encoding="utf-8")


def test_settings_do_not_materialize_on_boot(tmp_path: Path) -> None:
    package = tmp_path / "package"
    _seed_package(package)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    data = tmp_path / "data"
    env = _pantheon_env(workspace, data)
    env["PANTHEON_AGENT_PACKAGE_ROOT"] = str(package)

    settings = Settings.from_env(env)
    assert settings.agent_id == "com.pantheon.cursor"
    assert settings.instance_nickname == "Dev Box"
    assert settings.hub_url == "http://127.0.0.1:9999"
    assert settings.workspace == workspace.resolve()
    assert settings.data_dir.is_dir()
    assert settings.cursor_argv == ()
    assert not workspace_agent_dir(workspace).exists()


def test_settings_resolve_installed_runtime(tmp_path: Path) -> None:
    package = tmp_path / "package"
    _seed_package(package)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    from pantheon_cursor.cursor_runtime import materialize_cursor_agent

    materialize_cursor_agent(workspace, package_root=package)
    env = _pantheon_env(workspace, tmp_path / "data")
    env["PANTHEON_AGENT_PACKAGE_ROOT"] = str(package)
    settings = Settings.from_env(env)
    assert len(settings.cursor_argv) >= 1
    expected = workspace_agent_dir(workspace) / (
        "node.exe" if sys.platform == "win32" else "cursor-agent"
    )
    assert Path(settings.cursor_argv[0]).resolve() == expected.resolve()


def test_settings_reject_relative_workspace() -> None:
    with pytest.raises(ConfigError, match="WORKSPACE"):
        Settings.from_env({"WORKSPACE": "relative"})


def test_settings_ignore_cursor_agent_cli_override(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / "global-node.exe"
    outside.write_bytes(b"MZ")
    env = _pantheon_env(workspace, tmp_path / "data")
    env["CURSOR_AGENT_CLI"] = str(outside)
    settings = Settings.from_env(env)
    assert settings.cursor_argv == ()
