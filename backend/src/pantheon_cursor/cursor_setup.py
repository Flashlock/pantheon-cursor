"""Workspace-only Cursor CLI setup: status, materialize, login, API key.

Instance sandbox: child processes get an allowlisted env whose profile lives
under WORKSPACE. On Windows that includes AppData/ProgramFiles layout; on Linux
XDG dirs. PATH is OS system bins + in-sandbox agent only. Host credentials /
PATH are never inherited. Install fails closed if runtime smoke fails.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .cursor_runtime import (
    is_valid_runtime,
    materialize_cursor_agent,
    package_root_from_env,
    package_seed_dir,
    runtime_argv,
    workspace_agent_dir,
)

API_KEY_FILENAME = "cursor-api-key"
INSTANCE_USERNAME = "pantheon"
LOGIN_URL_RE = re.compile(r"https://[^\s\"'<>]+", re.IGNORECASE)
AUTH_NEEDED_RE = re.compile(
    r"(not\s+logged\s+in|not\s+authenticated|unauthenticated|please\s+log\s*in)",
    re.IGNORECASE,
)
AUTH_READY_RE = re.compile(
    r"(login\s+successful|(?<!not\s)logged\s+in|(?<!not\s)authenticated|signed\s+in)",
    re.IGNORECASE,
)

# OS ABI / CPU facts only — never host PATH, profile, or app installs.
_OS_ABI_ALLOWLIST = frozenset(
    {
        "Pathext",
        "PATHEXT",
        "SystemRoot",
        "windir",
        "ComSpec",
        "COMSPEC",
        "SystemDrive",
        "NUMBER_OF_PROCESSORS",
        "PROCESSOR_ARCHITECTURE",
        "PROCESSOR_IDENTIFIER",
        "PROCESSOR_LEVEL",
        "PROCESSOR_REVISION",
        "OS",
    }
)

_PANTHEON_PREFIXES = ("PANTHEON_",)
_PANTHEON_KEYS = frozenset(
    {
        "AGENT_SERVICE_PORT",
        "WORKSPACE",
        "PANTHEON_DATA_DIR",
    }
)

_DEFAULT_SYSTEM_ROOT = r"C:\Windows"


class CursorSetupError(RuntimeError):
    pass


def api_key_path(data_dir: Path) -> Path:
    return data_dir / API_KEY_FILENAME


def read_api_key(data_dir: Path) -> str | None:
    path = api_key_path(data_dir)
    if not path.is_file():
        return None
    value = path.read_text(encoding="utf-8").strip()
    return value or None


def write_api_key(data_dir: Path, api_key: str) -> None:
    key = api_key.strip()
    if not key:
        raise CursorSetupError("apiKey is required")
    data_dir.mkdir(parents=True, exist_ok=True)
    path = api_key_path(data_dir)
    path.write_text(key + "\n", encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass


def delete_api_key(data_dir: Path) -> None:
    path = api_key_path(data_dir)
    if path.is_file():
        path.unlink()


def workspace_cli_argv(workspace: Path) -> tuple[str, ...]:
    return runtime_argv(workspace_agent_dir(workspace)) or ()


def setup_is_ready(payload: dict[str, Any]) -> bool:
    return payload.get("runtime") == "ready" and payload.get("auth") == "ready"


def _homedrive_homepath(workspace: Path) -> tuple[str, str]:
    resolved = workspace.resolve()
    drive = resolved.drive
    if drive:
        rest = str(resolved)[len(drive) :]
        if not rest.startswith("\\") and not rest.startswith("/"):
            rest = "\\" + rest
        return drive, rest.replace("/", "\\")
    # POSIX-style / non-drive path
    return "", str(resolved)


def ensure_instance_layout(workspace: Path) -> dict[str, Path]:
    """Create instance-local profile layout under WORKSPACE (never host trees)."""
    root = workspace.resolve()
    layout: dict[str, Path] = {
        "root": root,
        "agent": workspace_agent_dir(root),
    }
    if sys.platform == "win32":
        layout.update(
            {
                "appdata": root / "AppData" / "Roaming",
                "local": root / "AppData" / "Local",
                "temp": root / "AppData" / "Local" / "Temp",
                "program_files": root / "Program Files",
                "program_files_x86": root / "Program Files (x86)",
                "program_data": root / "ProgramData",
                "public": root / "Users" / "Public",
            }
        )
        for directory in (
            layout["appdata"],
            layout["local"],
            layout["temp"],
            layout["program_files"],
            layout["program_files_x86"],
            layout["program_data"],
            layout["public"],
        ):
            directory.mkdir(parents=True, exist_ok=True)
    else:
        layout.update(
            {
                "config": root / ".config",
                "cache": root / ".cache",
                "data": root / ".local" / "share",
                "temp": root / ".cache" / "tmp",
            }
        )
        for directory in (
            layout["config"],
            layout["cache"],
            layout["data"],
            layout["temp"],
            root / ".cursor",
        ):
            directory.mkdir(parents=True, exist_ok=True)
    return layout


def _system_root(source: dict[str, str]) -> str:
    for key in ("SystemRoot", "windir"):
        value = (source.get(key) or "").strip()
        if value:
            return value.rstrip("\\/")
    return _DEFAULT_SYSTEM_ROOT


def jailed_env(
    workspace: Path,
    *,
    data_dir: Path | None = None,
    host_env: dict[str, str] | None = None,
    extra: dict[str, str] | None = None,
) -> dict[str, str]:
    """Build an allowlisted env with WORKSPACE as the entire user machine layout."""
    layout = ensure_instance_layout(workspace)
    root = layout["root"]
    source = dict(os.environ if host_env is None else host_env)
    env: dict[str, str] = {}

    for key, value in source.items():
        if key == "PATH" or key == "Path":
            continue  # synthesized below — never host user PATH
        if key in _OS_ABI_ALLOWLIST or key.startswith("PROCESSOR_"):
            env[key] = value
            continue
        if key in _PANTHEON_KEYS or key.startswith(_PANTHEON_PREFIXES):
            env[key] = value

    home = str(root)
    env["HOME"] = home
    env["USER"] = INSTANCE_USERNAME
    env["USERNAME"] = INSTANCE_USERNAME

    if sys.platform == "win32":
        system_root = _system_root(source)
        env["SystemRoot"] = system_root
        env["windir"] = system_root
        env.setdefault(
            "PATHEXT",
            source.get("PATHEXT") or source.get("Pathext") or ".COM;.EXE;.BAT;.CMD",
        )
        env.setdefault("ComSpec", str(Path(system_root) / "System32" / "cmd.exe"))
        if "SystemDrive" not in env and len(system_root) >= 2 and system_root[1] == ":":
            env["SystemDrive"] = system_root[:2]
        path_parts = [
            str(Path(system_root) / "System32"),
            str(layout["agent"]),
        ]
        env["PATH"] = os.pathsep.join(path_parts)
        env["USERPROFILE"] = home
        drive, path = _homedrive_homepath(root)
        if drive:
            env["HOMEDRIVE"] = drive
            env["HOMEPATH"] = path
        env["APPDATA"] = str(layout["appdata"])
        env["LOCALAPPDATA"] = str(layout["local"])
        env["TEMP"] = str(layout["temp"])
        env["TMP"] = str(layout["temp"])
        env["ProgramFiles"] = str(layout["program_files"])
        env["ProgramFiles(x86)"] = str(layout["program_files_x86"])
        env["ProgramData"] = str(layout["program_data"])
        env["ALLUSERSPROFILE"] = str(layout["program_data"])
        env["PUBLIC"] = str(layout["public"])
    else:
        # PATH: system bins + in-sandbox agent only (absolute argv still preferred).
        env["PATH"] = os.pathsep.join(["/usr/bin", "/bin", str(layout["agent"])])
        env["XDG_CONFIG_HOME"] = str(layout["config"])
        env["XDG_CACHE_HOME"] = str(layout["cache"])
        env["XDG_DATA_HOME"] = str(layout["data"])
        env["TMPDIR"] = str(layout["temp"])
        env["TMP"] = str(layout["temp"])
        env["TEMP"] = str(layout["temp"])

    # Never inherit host Cursor credentials.
    for key in list(env):
        if key == "CURSOR_API_KEY" or key.startswith("CURSOR_"):
            del env[key]

    if data_dir is not None:
        key = read_api_key(data_dir)
        if key:
            env["CURSOR_API_KEY"] = key

    if extra:
        for key, value in extra.items():
            if key.startswith("CURSOR_") and key != "CURSOR_API_KEY":
                continue
            if key in {"PATH", "Path"}:
                continue
            env[key] = value
    return env


def extract_login_url(text: str) -> str | None:
    for match in LOGIN_URL_RE.finditer(text or ""):
        url = match.group(0).rstrip(").,;]")
        if "cursor" in url.lower() or "login" in url.lower() or "auth" in url.lower():
            return url
    match = LOGIN_URL_RE.search(text or "")
    return match.group(0).rstrip(").,;]") if match else None


_HOST_BROWSER_ENV_KEYS = (
    "PATH",
    "HOME",
    "USER",
    "DISPLAY",
    "WAYLAND_DISPLAY",
    "XDG_RUNTIME_DIR",
    "DBUS_SESSION_BUS_ADDRESS",
    "XDG_CURRENT_DESKTOP",
    "DESKTOP_SESSION",
    "LANG",
)


def open_host_default_browser(url: str) -> None:
    """Open an https URL with the host OS default browser (outside the jail).

    Temporary until Hub can open external URLs for MFEs. Uses the platform URL
    handler — not a hard-coded browser binary — and never runs under jailed_env.
    """
    if not url.startswith(("https://", "http://")):
        raise CursorSetupError("Refusing to open non-http(s) login URL")
    if sys.platform == "win32":
        os.startfile(url)  # type: ignore[attr-defined]
        return
    if sys.platform == "darwin":
        subprocess.Popen(["open", url], start_new_session=True)
        return
    host = os.environ
    env = {key: host[key] for key in _HOST_BROWSER_ENV_KEYS if key in host}
    xdg = "/usr/bin/xdg-open" if Path("/usr/bin/xdg-open").is_file() else "xdg-open"
    subprocess.Popen([xdg, url], env=env or None, start_new_session=True)


def parse_auth_status(text: str) -> str:
    # Check negative phrases first — "Not logged in" contains "logged in".
    if AUTH_NEEDED_RE.search(text or ""):
        return "needed"
    if AUTH_READY_RE.search(text or ""):
        return "ready"
    return "needed"


@dataclass
class LoginSession:
    process: asyncio.subprocess.Process | None = None
    login_url: str | None = None
    error: str | None = None
    browser_open_error: str | None = None
    reader_task: asyncio.Task[None] | None = None

    async def close(self) -> None:
        if self.reader_task and not self.reader_task.done():
            self.reader_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self.reader_task
        self.reader_task = None
        proc = self.process
        self.process = None
        if proc is None or proc.returncode is not None:
            return
        with contextlib.suppress(ProcessLookupError):
            proc.terminate()
        try:
            await asyncio.wait_for(proc.wait(), timeout=3)
        except (asyncio.TimeoutError, ProcessLookupError):
            with contextlib.suppress(ProcessLookupError):
                proc.kill()


async def run_cli(
    argv: tuple[str, ...],
    workspace: Path,
    *cli_args: str,
    data_dir: Path | None = None,
    timeout: float = 20.0,
    extra_env: dict[str, str] | None = None,
) -> tuple[int, str]:
    if not argv:
        raise CursorSetupError("cursor-agent runtime missing under WORKSPACE/bin/cursor-agent")
    env = jailed_env(workspace, data_dir=data_dir, extra=extra_env)
    spawn_kwargs: dict[str, Any] = {}
    if sys.platform == "win32":
        spawn_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    process = await asyncio.create_subprocess_exec(
        *argv,
        *cli_args,
        cwd=str(workspace),
        env=env,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        **spawn_kwargs,
    )
    try:
        stdout, _ = await asyncio.wait_for(process.communicate(), timeout=timeout)
    except asyncio.TimeoutError as exc:
        with contextlib.suppress(ProcessLookupError):
            process.kill()
        raise CursorSetupError(f"cursor-agent {' '.join(cli_args)} timed out") from exc
    text = (stdout or b"").decode("utf-8", errors="replace")
    code = process.returncode if process.returncode is not None else 1
    return code, text


async def probe_auth(
    workspace: Path,
    data_dir: Path,
    *,
    argv: tuple[str, ...] | None = None,
) -> tuple[str, str]:
    """Return (auth_status, detail). Fail closed: only ready on clear proof."""
    if read_api_key(data_dir):
        return "ready", "API key configured"
    cli = argv if argv is not None else workspace_cli_argv(workspace)
    if not cli:
        return "needed", "Install Cursor agent into this workspace first"
    try:
        code, text = await run_cli(cli, workspace, "status", data_dir=data_dir, timeout=20)
    except CursorSetupError as exc:
        return "needed", str(exc)
    status = parse_auth_status(text)
    detail = text.strip().splitlines()[-1] if text.strip() else f"exit {code}"
    # Ready only when CLI succeeds and output clearly says logged in.
    if status == "ready" and code == 0:
        return "ready", detail
    return "needed", detail


async def setup_status(
    workspace: Path,
    data_dir: Path,
    *,
    package_root: Path | None = None,
    login_url: str | None = None,
) -> dict[str, Any]:
    root = package_root if package_root is not None else package_root_from_env()
    runtime_dir = workspace_agent_dir(workspace)
    runtime_ready = is_valid_runtime(runtime_dir)
    seed = package_seed_dir(root)
    seed_ready = bool(seed and is_valid_runtime(seed))
    auth = "needed"
    detail = ""
    if runtime_ready:
        auth, detail = await probe_auth(workspace, data_dir)
    else:
        detail = (
            "Cursor agent not installed in WORKSPACE/bin/cursor-agent"
            if seed_ready
            else "Package seed missing; reinstall pantheon-cursor package"
        )
    payload: dict[str, Any] = {
        "runtime": "ready" if runtime_ready else "missing",
        "auth": auth if runtime_ready else "needed",
        "detail": detail,
        "seed": "ready" if seed_ready else "missing",
        "workspaceAgentDir": str(runtime_dir),
    }
    if login_url:
        payload["loginUrl"] = login_url
    return payload


async def smoke_node_crypto(
    workspace: Path,
    node_exe: str,
    *,
    data_dir: Path | None = None,
    timeout: float = 20.0,
) -> None:
    """Fail closed if in-sandbox Node cannot initialize crypto under the jail."""
    ensure_instance_layout(workspace)
    try:
        code, text = await run_cli(
            (node_exe,),
            workspace,
            "-e",
            "require('crypto').randomBytes(16); console.log('ok')",
            data_dir=data_dir,
            timeout=timeout,
        )
    except CursorSetupError as exc:
        raise CursorSetupError(
            f"In-sandbox Node failed crypto smoke test: {exc}"
        ) from exc
    if code != 0 or "ok" not in (text or "").lower():
        detail = (text or "").strip() or f"exit {code}"
        raise CursorSetupError(
            "In-sandbox Node failed crypto smoke test under instance jail "
            f"(CSPRNG/init). Detail: {detail}"
        )


async def smoke_linux_agent(
    workspace: Path,
    argv: tuple[str, ...],
    *,
    data_dir: Path | None = None,
    timeout: float = 20.0,
) -> None:
    """Fail closed if in-sandbox cursor-agent cannot start under the jail."""
    ensure_instance_layout(workspace)
    try:
        code, text = await run_cli(
            argv,
            workspace,
            "--version",
            data_dir=data_dir,
            timeout=timeout,
        )
    except CursorSetupError as exc:
        raise CursorSetupError(
            f"In-sandbox cursor-agent failed smoke test: {exc}"
        ) from exc
    if code != 0:
        detail = (text or "").strip() or f"exit {code}"
        raise CursorSetupError(
            "In-sandbox cursor-agent failed smoke test under instance jail. "
            f"Detail: {detail}"
        )


async def install_runtime(
    workspace: Path,
    *,
    package_root: Path | None = None,
    data_dir: Path | None = None,
) -> tuple[str, ...]:
    root = package_root if package_root is not None else package_root_from_env()
    seed = package_seed_dir(root)
    if seed is None or not is_valid_runtime(seed):
        raise CursorSetupError(
            "Package seed missing under bin/cursor-agent; reinstall pantheon-cursor package"
        )
    ensure_instance_layout(workspace)
    target = materialize_cursor_agent(workspace, package_root=root)
    if target is None or not is_valid_runtime(target):
        raise CursorSetupError("Failed to materialize cursor-agent into WORKSPACE")
    argv = runtime_argv(target)
    if not argv:
        raise CursorSetupError("Materialized cursor-agent is incomplete")
    if sys.platform == "win32":
        await smoke_node_crypto(workspace, argv[0], data_dir=data_dir)
    else:
        await smoke_linux_agent(workspace, argv, data_dir=data_dir)
    return argv


async def start_login(
    workspace: Path,
    data_dir: Path,
    session: LoginSession,
    *,
    argv: tuple[str, ...] | None = None,
    url_timeout: float = 30.0,
) -> str:
    cli = argv if argv is not None else workspace_cli_argv(workspace)
    if not cli:
        raise CursorSetupError("Install Cursor agent into this workspace first")
    await session.close()
    session.login_url = None
    session.error = None
    session.browser_open_error = None
    env = jailed_env(workspace, data_dir=data_dir)
    spawn_kwargs: dict[str, Any] = {}
    if sys.platform == "win32":
        spawn_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    process = await asyncio.create_subprocess_exec(
        *cli,
        "login",
        cwd=str(workspace),
        env=env,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        **spawn_kwargs,
    )
    session.process = process
    buffer = ""

    async def _read() -> None:
        nonlocal buffer
        assert process.stdout is not None
        try:
            while True:
                chunk = await process.stdout.read(1024)
                if not chunk:
                    break
                buffer += chunk.decode("utf-8", errors="replace")
                if session.login_url is None:
                    found = extract_login_url(buffer)
                    if found:
                        session.login_url = found
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # pragma: no cover
            session.error = str(exc)

    session.reader_task = asyncio.create_task(_read())
    deadline = asyncio.get_running_loop().time() + url_timeout
    while session.login_url is None and session.error is None:
        if process.returncode is not None:
            await asyncio.sleep(0.05)
            if session.login_url is None:
                session.login_url = extract_login_url(buffer)
            if session.login_url:
                break
            raise CursorSetupError(
                buffer.strip() or "cursor-agent login exited without a URL"
            )
        if asyncio.get_running_loop().time() >= deadline:
            raise CursorSetupError("Timed out waiting for Cursor login URL")
        await asyncio.sleep(0.05)
    if session.error:
        raise CursorSetupError(session.error)
    if not session.login_url:
        raise CursorSetupError("No login URL from cursor-agent login")
    try:
        open_host_default_browser(session.login_url)
    except Exception as exc:
        # Non-fatal: login process stays up; MFE can open loginUrl as fallback.
        session.browser_open_error = str(exc)
    return session.login_url


async def run_logout(
    workspace: Path,
    data_dir: Path,
    *,
    argv: tuple[str, ...] | None = None,
) -> None:
    delete_api_key(data_dir)
    cli = argv if argv is not None else workspace_cli_argv(workspace)
    if not cli:
        return
    try:
        await run_cli(cli, workspace, "logout", data_dir=data_dir, timeout=20)
    except CursorSetupError:
        pass
