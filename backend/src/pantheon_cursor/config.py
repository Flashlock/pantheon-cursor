from __future__ import annotations

import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path


class ConfigError(RuntimeError):
    pass


def _required(env: dict[str, str], name: str) -> str:
    value = env.get(name, "").strip()
    if not value:
        raise ConfigError(f"{name} is required")
    return value


def _node_pair(directory: Path) -> tuple[str, ...] | None:
    node = directory / "node.exe"
    for script in (directory / "index.js", directory / "dist" / "index.js"):
        if node.is_file() and script.is_file():
            return (str(node), str(script))
    return None


def _launch_path(path: Path) -> tuple[str, ...] | None:
    if path.suffix.lower() in {".cmd", ".bat", ".ps1"}:
        return _node_pair(path.parent)
    return (str(path),) if path.is_file() else None


def _cursor_argv(env: dict[str, str]) -> tuple[str, ...]:
    explicit = env.get("CURSOR_AGENT_CLI", "").strip()
    if explicit:
        path = Path(explicit).expanduser()
        if not path.is_absolute() or not path.is_file():
            raise ConfigError("CURSOR_AGENT_CLI must be an existing absolute file")
        launch = _launch_path(path)
        if launch is None:
            raise ConfigError("CURSOR_AGENT_CLI wrapper has no adjacent node.exe and index.js")
        return launch
    for name in ("agent", "cursor-agent"):
        found = shutil.which(name)
        if found:
            launch = _launch_path(Path(found))
            if launch is not None:
                return launch
    if sys.platform == "win32":
        local_raw = env.get("LOCALAPPDATA", "").strip()
        if not local_raw:
            profile = env.get("USERPROFILE", "").strip()
            local_raw = str(Path(profile) / "AppData" / "Local") if profile else ""
        local = Path(local_raw)
        flat = _node_pair(local / "cursor-agent")
        if flat:
            return flat
        candidates = (
            local / "cursor-agent" / "agent.exe",
            local / "cursor-agent" / "cursor-agent.exe",
            local / "Programs" / "cursor" / "resources" / "app" / "bin" / "agent.exe",
            local / "Programs" / "cursor" / "resources" / "app" / "bin" / "agent",
        )
        for candidate in candidates:
            if candidate.is_file():
                return (str(candidate),)
        app = local / "Programs" / "cursor" / "resources" / "app" / "out" / "cli" / "index.js"
        node_exe = local / "Programs" / "cursor" / "resources" / "app" / "node.exe"
        if node_exe.is_file() and app.is_file():
            return (str(node_exe), str(app))
        version_root = local / "cursor-agent" / "versions"
        if version_root.is_dir():
            for directory in sorted(version_root.iterdir(), reverse=True):
                launch = _node_pair(directory)
                if launch:
                    return launch
    # Keep HTTP health available and let the background ACP startup report a
    # precise degraded error instead of crashing the whole agent before bind.
    return ("agent",)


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
        return cls(
            instance_id=_required(env, "PANTHEON_INSTANCE_ID"),
            instance_nickname=env.get("PANTHEON_INSTANCE_NICKNAME", "").strip(),
            agent_id=env.get("PANTHEON_AGENT_ID", "com.pantheon.cursor"),
            proxy_secret=_required(env, "PANTHEON_PROXY_SECRET"),
            workspace=workspace,
            data_dir=data_dir.resolve(),
            cursor_argv=_cursor_argv(env),
            port=port,
            hub_url=hub_url,
            hub_token=_required(env, "PANTHEON_INSTANCE_TOKEN"),
        )
