from __future__ import annotations

import asyncio
import contextlib
import logging
import subprocess
import sys
import time
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pantheon_cursor import MAX_NDJSON_BYTES

from .normalize import normalize_event
from .rpc import JsonRpc, RpcError

log = logging.getLogger(__name__)
HitlHandler = Callable[[str, dict[str, Any]], Awaitable[Any]]
EventHandler = Callable[[dict[str, Any]], Awaitable[None]]
PROMPT_TIMEOUT_SECONDS = 15 * 60


class AcpError(RuntimeError):
    pass


class PromptConflict(AcpError):
    pass


@dataclass
class SessionEntry:
    """A live ACP session plus its lifecycle state.

    Keeping ``draft``/``created_at`` on the same entry as ``state`` means the
    ACP client is the single source of truth for whether a session is a draft;
    there is no parallel map to keep in sync.
    """

    state: dict[str, Any]
    draft: bool = False
    created_at: float = 0.0  # time.monotonic(); only meaningful while draft


class AcpClient:
    def __init__(
        self,
        argv: tuple[str, ...],
        workspace: Path,
        hitl_handler: HitlHandler,
        mcp_servers: list[dict[str, Any]] | None = None,
        event_handler: EventHandler | None = None,
    ):
        self.argv = argv
        self.workspace = workspace
        self.hitl_handler = hitl_handler
        self.mcp_servers = mcp_servers or []
        self.event_handler = event_handler
        self.process: asyncio.subprocess.Process | None = None
        self.rpc: JsonRpc | None = None
        self.status = "starting"
        self.detail: str | None = None
        self.capabilities: dict[str, Any] = {}
        self._stderr_task: asyncio.Task[None] | None = None
        self._prompt_lock = asyncio.Lock()
        self._events: deque[dict[str, Any]] = deque(maxlen=1000)
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()
        self._sessions: dict[str, SessionEntry] = {}
        self.last_stderr: str | None = None
        self._active_prompt_task: asyncio.Task[None] | None = None
        self._active_prompt_session_id: str | None = None

    @property
    def prompt_active(self) -> bool:
        return self._prompt_lock.locked()

    def prompt_running_for(self, session_id: str) -> bool:
        """Startup hint: a prompt task appears active for this session."""
        return self._active_prompt_session_id == session_id

    def retained_transcript(self, session_id: str) -> list[dict[str, Any]]:
        """Current retained transcript events for a session (in-memory buffer)."""
        return [
            event
            for event in self._events
            if event.get("sessionId") in {None, session_id}
        ]

    async def _emit_prompt_complete(self, session_id: str, result: Any) -> None:
        await self._on_notification(
            "pantheon/prompt_complete",
            {"sessionId": session_id, "result": result},
        )

    async def emit_hitl(
        self,
        session_id: str,
        breakpoint_id: str,
        method: str,
        params: dict[str, Any],
        *,
        title: str | None = None,
        message: str | None = None,
    ) -> None:
        payload: dict[str, Any] = {
            "sessionId": session_id,
            "breakpointId": breakpoint_id,
            "method": method,
            "params": params,
            "title": title
            or params.get("title")
            or params.get("message")
            or params.get("question"),
            "message": message
            or params.get("message")
            or params.get("description")
            or params.get("summary"),
            "options": params.get("options"),
            "questions": params.get("questions"),
        }
        if params.get("chatId") is not None:
            payload["chatId"] = params.get("chatId")
        if params.get("plan") is not None:
            payload["plan"] = params.get("plan")
        await self._on_notification("pantheon/hitl", payload)

    async def start(self) -> None:
        try:
            # Windowed prod builds have no console; without CREATE_NO_WINDOW,
            # Windows allocates a visible console for the Cursor ACP child.
            spawn_kwargs: dict[str, Any] = {}
            if sys.platform == "win32":
                spawn_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
            self.process = await asyncio.create_subprocess_exec(
                *self.argv,
                "acp",
                cwd=self.workspace,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                limit=MAX_NDJSON_BYTES + 1,
                **spawn_kwargs,
            )
            assert self.process.stdout and self.process.stdin and self.process.stderr
            self._stderr_task = asyncio.create_task(self._log_stderr(self.process.stderr))
            self.rpc = JsonRpc(
                self.process.stdout, self.process.stdin, self._on_request, self._on_notification
            )
            self.rpc.start()
            result = await asyncio.wait_for(
                self.rpc.request(
                    "initialize",
                    {
                        "protocolVersion": 1,
                        "clientCapabilities": {
                            "fs": {"readTextFile": False, "writeTextFile": False},
                            "terminal": False,
                            "session": {"configOptions": {"boolean": {}}},
                        },
                        "clientInfo": {
                            "name": "pantheon-cursor",
                            "title": "Pantheon Cursor",
                            "version": "0.1.0",
                        },
                    },
                ),
                timeout=60,
            )
            if not isinstance(result, dict):
                raise AcpError("invalid initialize response")
            if result.get("protocolVersion") not in {None, 1}:
                raise AcpError(
                    f"unsupported ACP protocol version: {result.get('protocolVersion')}"
                )
            self.capabilities = result.get("agentCapabilities") or result.get("capabilities") or {}
            methods = result.get("authMethods") or []
            if methods:
                method = next(
                    (
                        item
                        for item in methods
                        if isinstance(item, dict) and item.get("id") == "cursor_login"
                    ),
                    methods[0],
                )
                method_id = method.get("id") if isinstance(method, dict) else method
                await self.rpc.request("authenticate", {"methodId": method_id})
            self.status = "ready"
            self.detail = None
        except Exception as exc:
            self.status = "degraded"
            self.detail = str(exc) or type(exc).__name__
            log.error("Cursor ACP startup failed (%s): %r", type(exc).__name__, exc)
            await self.close()

    async def close(self) -> None:
        if self.rpc:
            await self.rpc.close()
            self.rpc = None
        if self.process and self.process.returncode is None:
            self.process.terminate()
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self.process.wait(), 5)
            if self.process.returncode is None:
                self.process.kill()
                await self.process.wait()
        if self._stderr_task:
            self._stderr_task.cancel()
            await asyncio.gather(self._stderr_task, return_exceptions=True)
        self.process = None
        # Drafts never outlive the process; drop them so they can't leak.
        for session_id in [sid for sid, entry in self._sessions.items() if entry.draft]:
            self._sessions.pop(session_id, None)

    def _ready(self) -> JsonRpc:
        if self.status != "ready" or self.rpc is None:
            raise AcpError(self.detail or "Cursor ACP is unavailable")
        return self.rpc

    def _entry(self, session_id: str) -> SessionEntry:
        entry = self._sessions.get(session_id)
        if entry is None:
            entry = SessionEntry(state={"sessionId": session_id})
            self._sessions[session_id] = entry
        return entry

    async def new_session(self) -> dict[str, Any]:
        result = await self._ready().request(
            "session/new",
            {"cwd": str(self.workspace), "mcpServers": self._supported_mcp_servers()},
        )
        if isinstance(result, dict) and result.get("sessionId"):
            self._sessions[str(result["sessionId"])] = SessionEntry(state=result)
        return result

    async def new_draft_session(self) -> dict[str, Any]:
        result = await self.new_session()
        session_id = result.get("sessionId") if isinstance(result, dict) else None
        if session_id:
            entry = self._sessions[str(session_id)]
            entry.draft = True
            entry.created_at = time.monotonic()
        return result

    def is_draft(self, session_id: str) -> bool:
        entry = self._sessions.get(session_id)
        return entry is not None and entry.draft

    def promote_draft(self, session_id: str) -> bool:
        entry = self._sessions.get(session_id)
        if entry is None or not entry.draft:
            return False
        entry.draft = False
        entry.created_at = 0.0
        return True

    def discard_session(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)

    def sweep_drafts(self, max_age_seconds: float) -> int:
        now = time.monotonic()
        stale = [
            sid
            for sid, entry in self._sessions.items()
            if entry.draft and now - entry.created_at > max_age_seconds
        ]
        for session_id in stale:
            self._sessions.pop(session_id, None)
        if stale:
            log.info("swept %d stale draft session(s)", len(stale))
        return len(stale)

    async def load_session(self, session_id: str) -> dict[str, Any]:
        # A session created by this live ACP process is already loaded. Cursor
        # rejects loading that same active session again, so return its current
        # advertised modes/config instead. `session/load` is for reconnecting
        # opaque IDs after this backend/ACP process restarts.
        entry = self._sessions.get(session_id)
        if entry is not None:
            return entry.state
        result = await self._ready().request(
            "session/load",
            {
                "sessionId": session_id,
                "cwd": str(self.workspace),
                "mcpServers": self._supported_mcp_servers(),
            },
        )
        state = self._entry(session_id).state
        if isinstance(result, dict):
            state.update(result)
        return state

    async def list_sessions(self) -> list[dict[str, Any]]:
        session_capabilities = self.capabilities.get("sessionCapabilities")
        if not (
            isinstance(session_capabilities, dict)
            and isinstance(session_capabilities.get("list"), dict)
        ):
            return []
        sessions: list[dict[str, Any]] = []
        cursor: str | None = None
        while True:
            params: dict[str, Any] = {"cwd": str(self.workspace)}
            if cursor:
                params["cursor"] = cursor
            result = await self._ready().request("session/list", params)
            if not isinstance(result, dict):
                raise AcpError("invalid session/list response")
            page = result.get("sessions")
            if isinstance(page, list):
                sessions.extend(item for item in page if isinstance(item, dict))
            next_cursor = result.get("nextCursor")
            if not isinstance(next_cursor, str) or not next_cursor:
                return sessions
            cursor = next_cursor

    def _supported_mcp_servers(self) -> list[dict[str, Any]]:
        advertised = self.capabilities.get("mcpCapabilities") or self.capabilities.get("mcp")
        supports_http = isinstance(advertised, dict) and advertised.get("http") is True
        return self.mcp_servers if supports_http else []

    async def prompt(self, session_id: str, text: str) -> Any:
        if self._prompt_lock.locked():
            raise PromptConflict("another prompt is already active")
        async with self._prompt_lock:
            result = await self._ready().request(
                "session/prompt",
                {"sessionId": session_id, "prompt": [{"type": "text", "text": text}]},
            )
            await self._emit_prompt_complete(session_id, result)
            return result

    async def schedule_prompt(self, session_id: str, text: str) -> None:
        if self._prompt_lock.locked():
            raise PromptConflict("another prompt is already active")
        self._active_prompt_session_id = session_id
        self._active_prompt_task = asyncio.create_task(
            self._run_prompt(session_id, text),
            name=f"prompt-{session_id}",
        )

    async def _run_prompt(self, session_id: str, text: str) -> None:
        self._active_prompt_session_id = session_id
        try:
            async with self._prompt_lock:
                try:
                    result = await asyncio.wait_for(
                        self._ready().request(
                            "session/prompt",
                            {"sessionId": session_id, "prompt": [{"type": "text", "text": text}]},
                        ),
                        timeout=PROMPT_TIMEOUT_SECONDS,
                    )
                    await self._emit_prompt_complete(session_id, result)
                except asyncio.TimeoutError:
                    log.error("prompt timed out for session %s", session_id)
                    await self._on_notification(
                        "pantheon/error",
                        {"sessionId": session_id, "message": "Prompt timed out"},
                    )
                    await self._emit_prompt_complete(session_id, {"stopReason": "timeout"})
                except asyncio.CancelledError:
                    log.info("prompt cancelled for session %s", session_id)
                    await self._emit_prompt_complete(session_id, {"stopReason": "cancelled"})
                    raise
                except Exception as exc:
                    log.exception("prompt failed for session %s", session_id)
                    await self._on_notification(
                        "pantheon/error",
                        {"sessionId": session_id, "message": str(exc)},
                    )
                    await self._emit_prompt_complete(session_id, {"stopReason": "error"})
        finally:
            self._active_prompt_task = None
            if self._active_prompt_session_id == session_id:
                self._active_prompt_session_id = None

    async def cancel(self, session_id: str) -> None:
        await self._ready().notify("session/cancel", {"sessionId": session_id})
        task = self._active_prompt_task
        if task and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        elif not self._prompt_lock.locked():
            await self._emit_prompt_complete(session_id, {"stopReason": "cancelled"})

    async def set_config(self, session_id: str, config_id: str, value: Any) -> Any:
        result = await self._ready().request(
            "session/set_config_option",
            {"sessionId": session_id, "configId": config_id, "value": value},
        )
        if isinstance(result, dict):
            state = self._entry(session_id).state
            state.update(result)
            if isinstance(result.get("configOptions"), list):
                state["configOptions"] = result["configOptions"]
        return result

    async def set_mode(self, session_id: str, mode_id: str) -> Any:
        try:
            result = await self._ready().request(
                "session/set_mode", {"sessionId": session_id, "modeId": mode_id}
            )
            if isinstance(result, dict):
                state = self._entry(session_id).state
                state.update(result)
                if isinstance(result.get("configOptions"), list):
                    state["configOptions"] = result["configOptions"]
            return result
        except RpcError as exc:
            if exc.code != -32601:
                raise
            return await self.set_config(session_id, "mode", mode_id)

    async def _on_request(self, method: str, params: dict[str, Any]) -> Any:
        if method in {
            "session/request_permission",
            "cursor/ask_question",
            "cursor/create_plan",
        }:
            return await self.hitl_handler(method, params)
        raise AcpError(f"unsupported ACP request: {method}")

    async def _on_notification(self, method: str, params: dict[str, Any]) -> None:
        event = normalize_event(method, params)
        session_id = event.get("sessionId")
        if isinstance(session_id, str) and event.get("type") == "config":
            state = self._entry(session_id).state
            if isinstance(event.get("configOptions"), list):
                state["configOptions"] = event["configOptions"]
            if event.get("modeId") is not None:
                modes = state.get("modes") if isinstance(state.get("modes"), dict) else {}
                modes["currentModeId"] = event["modeId"]
                state["modes"] = modes
            event = {"type": "config", **state}
        self._events.append(event)
        for queue in tuple(self._subscribers):
            if queue.full():
                with contextlib.suppress(asyncio.QueueEmpty):
                    queue.get_nowait()
            queue.put_nowait(event)
        if self.event_handler is not None:
            await self.event_handler(event)

    async def subscribe(self, session_id: str | None = None):
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=256)
        self._subscribers.add(queue)
        try:
            # Register first so nothing is missed, then skip live copies of the
            # same event objects already yielded during history replay.
            snapshot = list(self._events)
            replayed = {id(event) for event in snapshot}
            for event in snapshot:
                if session_id is None or event.get("sessionId") in {None, session_id}:
                    yield event
            yield {"type": "stream_ready", "sessionId": session_id}
            while True:
                event = await queue.get()
                if id(event) in replayed:
                    continue
                if session_id is None or event.get("sessionId") in {None, session_id}:
                    yield event
        finally:
            self._subscribers.discard(queue)

    async def _log_stderr(self, stream: asyncio.StreamReader) -> None:
        while line := await stream.readline():
            decoded = line.decode(errors="replace").rstrip()
            self.last_stderr = decoded
            log.info("cursor-acp: %s", decoded)
