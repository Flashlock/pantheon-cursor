from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from pantheon_cursor.cursor_runtime import SEED_MARKER
from pantheon_cursor.cursor_setup import (
    CursorSetupError,
    extract_login_url,
    install_runtime,
    jailed_env,
    parse_auth_status,
    probe_auth,
    read_api_key,
    setup_is_ready,
    setup_status,
    write_api_key,
)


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


def test_extract_login_url() -> None:
    text = "Visit https://cursor.com/login?token=abc to continue\n"
    assert extract_login_url(text) == "https://cursor.com/login?token=abc"


def test_parse_auth_status_fail_closed() -> None:
    assert parse_auth_status("Login successful\n") == "ready"
    assert parse_auth_status("Not logged in\n") == "needed"
    assert parse_auth_status("something else") == "needed"


def test_api_key_roundtrip(tmp_path: Path) -> None:
    data = tmp_path / "data"
    write_api_key(data, " key_test ")
    assert read_api_key(data) == "key_test"


def test_jailed_env_is_allowlisted_instance_home(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    data = tmp_path / "data"
    write_api_key(data, "workspace-key")
    empty = tmp_path / "empty-data"
    empty.mkdir()
    host = {
        "PATH": "C:\\Users\\host\\AppData\\Local\\Programs\\node;C:\\Windows\\System32",
        "SystemRoot": "C:\\Windows",
        "APPDATA": "C:\\Users\\host\\AppData\\Roaming",
        "LOCALAPPDATA": "C:\\Users\\host\\AppData\\Local",
        "USERPROFILE": "C:\\Users\\host",
        "HOME": "C:\\Users\\host",
        "USERNAME": "hostuser",
        "ProgramFiles": "C:\\Program Files",
        "ProgramFiles(x86)": "C:\\Program Files (x86)",
        "ProgramData": "C:\\ProgramData",
        "PUBLIC": "C:\\Users\\Public",
        "CURSOR_API_KEY": "host-key",
        "CURSOR_SOMETHING": "nope",
        "PANTHEON_INSTANCE_ID": "inst",
        "SECRET_LEAK": "should-not-pass",
    }
    env = jailed_env(workspace, data_dir=data, host_env=host)
    root = workspace.resolve()
    agent = root / "bin" / "cursor-agent"
    assert env["HOME"] == str(root)
    assert env["USERNAME"] == "pantheon"
    assert env["CURSOR_API_KEY"] == "workspace-key"
    assert "CURSOR_SOMETHING" not in env
    assert "SECRET_LEAK" not in env
    if sys.platform == "win32":
        assert env["PATH"] == os.pathsep.join(
            [r"C:\Windows\System32", str(agent)]
        )
        assert "Users\\host" not in env["PATH"]
        assert "C:\\Program Files" not in env["PATH"]
        assert env["USERPROFILE"] == str(root)
        assert env["APPDATA"] == str(root / "AppData" / "Roaming")
        assert env["LOCALAPPDATA"] == str(root / "AppData" / "Local")
        assert env["TEMP"] == str(root / "AppData" / "Local" / "Temp")
        assert "Users\\host" not in env["APPDATA"]
        assert env["ProgramFiles"] == str(root / "Program Files")
        assert env["ProgramFiles(x86)"] == str(root / "Program Files (x86)")
        assert env["ProgramData"] == str(root / "ProgramData")
        assert env["ALLUSERSPROFILE"] == str(root / "ProgramData")
        assert env["PUBLIC"] == str(root / "Users" / "Public")
        assert env["ProgramFiles"] != "C:\\Program Files"
        assert (root / "Program Files").is_dir()
        assert (root / "ProgramData").is_dir()
        assert (root / "Users" / "Public").is_dir()
    else:
        assert env["PATH"] == os.pathsep.join(["/usr/bin", "/bin", str(agent)])
        assert env["XDG_CONFIG_HOME"] == str(root / ".config")
        assert env["TMPDIR"] == str(root / ".cache" / "tmp")
    assert env["PANTHEON_INSTANCE_ID"] == "inst"
    env_no_file = jailed_env(workspace, data_dir=empty, host_env=host)
    assert "CURSOR_API_KEY" not in env_no_file


def _smoke_patch_target() -> str:
    if sys.platform == "win32":
        return "pantheon_cursor.cursor_setup.smoke_node_crypto"
    return "pantheon_cursor.cursor_setup.smoke_linux_agent"


@pytest.mark.asyncio
async def test_install_runtime_materializes(tmp_path: Path) -> None:
    package = tmp_path / "package"
    _seed_package(package)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    with patch(_smoke_patch_target(), new=AsyncMock(return_value=None)):
        argv = await install_runtime(workspace, package_root=package)
    if sys.platform == "win32":
        assert Path(argv[0]).name == "node.exe"
        assert (workspace / "bin" / "cursor-agent" / "index.js").is_file()
        assert (workspace.resolve() / "Program Files").is_dir()
    else:
        assert Path(argv[0]).name == "cursor-agent"
        assert (workspace.resolve() / ".config").is_dir()


@pytest.mark.asyncio
async def test_install_runtime_smoke_failure(tmp_path: Path) -> None:
    package = tmp_path / "package"
    _seed_package(package)
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    async def failing_smoke(*_args: Any, **_kwargs: Any) -> None:
        raise CursorSetupError("smoke failed Detail: exit 1")

    with patch(_smoke_patch_target(), new=AsyncMock(side_effect=failing_smoke)):
        with pytest.raises(CursorSetupError, match="smoke"):
            await install_runtime(workspace, package_root=package)


@pytest.mark.asyncio
async def test_install_runtime_requires_seed(tmp_path: Path) -> None:
    package = tmp_path / "package"
    package.mkdir()
    (package / "manifest.json").write_text("{}", encoding="utf-8")
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    with pytest.raises(CursorSetupError, match="Package seed missing"):
        await install_runtime(workspace, package_root=package)


@pytest.mark.asyncio
async def test_setup_status_missing_runtime(tmp_path: Path) -> None:
    package = tmp_path / "package"
    _seed_package(package)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    data = tmp_path / "data"
    data.mkdir()
    status = await setup_status(workspace, data, package_root=package)
    assert status["runtime"] == "missing"
    assert status["auth"] == "needed"
    assert status["seed"] == "ready"
    assert not setup_is_ready(status)


@pytest.mark.asyncio
async def test_setup_status_after_install_auth_needed(tmp_path: Path) -> None:
    package = tmp_path / "package"
    _seed_package(package)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    with patch(_smoke_patch_target(), new=AsyncMock(return_value=None)):
        await install_runtime(workspace, package_root=package)
    data = tmp_path / "data"
    data.mkdir()

    async def fake_run_cli(*_args: Any, **_kwargs: Any) -> tuple[int, str]:
        return 1, "Not logged in\n"

    with patch("pantheon_cursor.cursor_setup.run_cli", new=AsyncMock(side_effect=fake_run_cli)):
        status = await setup_status(workspace, data, package_root=package)
    assert status["runtime"] == "ready"
    assert status["auth"] == "needed"
    assert not setup_is_ready(status)


@pytest.mark.asyncio
async def test_probe_auth_ambiguous_is_needed(tmp_path: Path) -> None:
    package = tmp_path / "package"
    _seed_package(package)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    with patch(_smoke_patch_target(), new=AsyncMock(return_value=None)):
        await install_runtime(workspace, package_root=package)
    data = tmp_path / "data"
    data.mkdir()

    async def fake_run_cli(*_args: Any, **_kwargs: Any) -> tuple[int, str]:
        return 0, "weird output with no auth signal\n"

    with patch("pantheon_cursor.cursor_setup.run_cli", new=AsyncMock(side_effect=fake_run_cli)):
        auth, _detail = await probe_auth(workspace, data)
    assert auth == "needed"


@pytest.mark.asyncio
async def test_setup_status_api_key_ready(tmp_path: Path) -> None:
    package = tmp_path / "package"
    _seed_package(package)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    with patch(_smoke_patch_target(), new=AsyncMock(return_value=None)):
        await install_runtime(workspace, package_root=package)
    data = tmp_path / "data"
    write_api_key(data, "key_abc")
    status = await setup_status(workspace, data, package_root=package)
    assert status["runtime"] == "ready"
    assert status["auth"] == "ready"
    assert setup_is_ready(status)
