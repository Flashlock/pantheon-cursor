from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .cursor_runtime import package_root_from_env, resolve_cursor_argv


class ConfigError(RuntimeError):
    pass


def _required(env: dict[str, str], name: str) -> str:
    value = env.get(name, "").strip()
    if not value:
        raise ConfigError(f"{name} is required")
    return value


@dataclass(frozen=True, slots=True)
class Settings:
    instance_id: str
    instance_nickname: str
    agent_id: str
    proxy_secret: str
    workspace: Path
    data_dir: Path
    cursor_argv: tuple[str, ...]
    port: int
    hub_url: str | None
    hub_token: str | None

    @classmethod
    def from_env(cls, source: dict[str, str] | None = None) -> "Settings":
        env = dict(os.environ if source is None else source)
        workspace = Path(_required(env, "WORKSPACE")).expanduser()
        if not workspace.is_absolute() or not workspace.is_dir():
            raise ConfigError("WORKSPACE must be an existing absolute directory")
        workspace = workspace.resolve()
        data = env.get("PANTHEON_DATA_DIR", "").strip()
        data_dir = Path(data).expanduser() if data else Path.cwd() / ".pantheon-data"
        if not data_dir.is_absolute():
            raise ConfigError("PANTHEON_DATA_DIR must be absolute")
        data_dir.mkdir(parents=True, exist_ok=True)
        try:
            port = int(_required(env, "AGENT_SERVICE_PORT"))
        except ValueError as exc:
            raise ConfigError("AGENT_SERVICE_PORT must be an integer") from exc
        if not 1 <= port <= 65535:
            raise ConfigError("AGENT_SERVICE_PORT must be between 1 and 65535")
        host_uri = _required(env, "PANTHEON_HOST_URI")
        hub_url = host_uri.replace("pantheon+http://", "http://", 1).replace(
            "pantheon+https://", "https://", 1
        )
        # Resolve only; never materialize on boot (install is an explicit setup step).
        cursor_argv = resolve_cursor_argv(workspace, env, package_root=package_root_from_env(env))
        # Empty argv keeps HTTP up for setup APIs; ACP starts only after setup.
        return cls(
            instance_id=_required(env, "PANTHEON_INSTANCE_ID"),
            instance_nickname=env.get("PANTHEON_INSTANCE_NICKNAME", "").strip(),
            agent_id=env.get("PANTHEON_AGENT_ID", "com.pantheon.cursor"),
            proxy_secret=_required(env, "PANTHEON_PROXY_SECRET"),
            workspace=workspace,
            data_dir=data_dir.resolve(),
            cursor_argv=cursor_argv,
            port=port,
            hub_url=hub_url,
            hub_token=_required(env, "PANTHEON_INSTANCE_TOKEN"),
        )
