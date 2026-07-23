from __future__ import annotations

import sys

import pytest

from pantheon_cursor.config import ConfigError, Settings


def test_settings_validate_workspace_and_pantheon_env(tmp_path):
    executable = tmp_path / ("agent.exe" if sys.platform == "win32" else "agent")
    executable.write_text("")
    env = {
        "PANTHEON_INSTANCE_ID": "instance",
        "PANTHEON_INSTANCE_NICKNAME": "Dev Box",
        "PANTHEON_INSTANCE_TOKEN": "token",
        "PANTHEON_PROXY_SECRET": "secret",
        "PANTHEON_HOST_URI": "pantheon+http://127.0.0.1:9999",
        "AGENT_SERVICE_PORT": "8787",
        "WORKSPACE": str(tmp_path),
        "PANTHEON_DATA_DIR": str(tmp_path / "data"),
        "CURSOR_AGENT_CLI": str(executable),
    }
    settings = Settings.from_env(env)
    assert settings.agent_id == "com.pantheon.cursor"
    assert settings.instance_nickname == "Dev Box"
    assert settings.hub_url == "http://127.0.0.1:9999"
    assert settings.workspace == tmp_path.resolve()
    assert settings.data_dir.is_dir()


def test_settings_reject_relative_workspace(tmp_path):
    with pytest.raises(ConfigError, match="WORKSPACE"):
        Settings.from_env({"WORKSPACE": "relative"})
