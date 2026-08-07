from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import subprocess
import sys
import time
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pantheon_cursor import MAX_NDJSON_BYTES

# REMOVEME: see pantheon_cursor.acp_debug module docstring
from pantheon_cursor.acp_debug import acp_debug, capability_keys, summarize_client_request
from pantheon_cursor.cursor_runtime import plans_dir_for_workspace
from pantheon_cursor.plan_recover import parse_plan_path_candidate, resolve_existing_plan_uri
from pantheon_cursor.plan_uri import extract_plan_uri

from .normalize import normalize_event
from .rpc import JsonRpc, RpcError
from .session_state import apply_mode_id, merge_session_state

log = logging.getLogger(__name__)
HitlHandler = Callable[[str, dict[str, Any]], Awaitable[Any]]
EventHandler = Callable[[dict[str, Any]], Awaitable[None]]
SessionIdListProvider = Callable[[], Awaitable[list[str]]]
PROMPT_TIMEOUT_SECONDS = 15 * 60
RECONNECT_DELAYS_SECONDS = (0.5, 1.0, 2.0, 5.0, 10.0, 15.0, 30.0, 30.0, 30.0, 30.0)


class AcpError(RuntimeError):
    pass


class AcpUnavailable(AcpError):
    """ACP transport is down or restarting; REST should surface 503 + status."""

    def __init__(self, status: str, detail: str | None = None):
        self.acp_status = status
        super().__init__(detail or f"Cursor ACP is {status}")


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
        data_dir: Path | None = None,
    ):
        self.argv = argv
        self.workspace = workspace
        self.hitl_handler = hitl_handler
        self.mcp_servers = mcp_servers or []
        self.event_handler = event_handler
        self.data_dir = data_dir
        self.process: asyncio.subprocess.Process | None = None
        self.rpc: JsonRpc | None = None
        self.status = "starting"
        self.detail: str | None = None
        self.capabilities: dict[str, Any] = {}
        self._stderr_task: asyncio.Task[None] | None = None
        self._watch_task: asyncio.Task[None] | None = None
        self._reconnect_task: asyncio.Task[None] | None = None
        self._prompt_lock = asyncio.Lock()
        self._lifecycle_lock = asyncio.Lock()
        self._events: deque[dict[str, Any]] = deque(maxlen=1000)
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()
        self._sessions: dict[str, SessionEntry] = {}
        self.last_stderr: str | None = None
        self._active_prompt_task: asyncio.Task[None] | None = None
        self._active_prompt_session_id: str | None = None
        self._closing = False
        self.list_rehydrate_session_ids: SessionIdListProvider | None = None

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

    @staticmethod
    def _message_count(events: list[dict[str, Any]]) -> int:
        return sum(1 for event in events if event.get("type") == "message")

    async def _emit_prompt_complete(
        self, session_id: str, result: Any, *, error: str | None = None
    ) -> None:
        stop_reason = result.get("stopReason") if isinstance(result, dict) else None
        # REMOVEME: see pantheon_cursor.acp_debug module docstring
        acp_debug(
            "acp.prompt_done",
            sessionId=session_id,
            stopReason=stop_reason,
            error=error,
        )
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

    async def emit_plan_link(
        self,
        session_id: str,
        *,
        plan_uri: str,
        name: str,
        chat_id: str | None = None,
        tool_call_id: str | None = None,
        todos: list[Any] | None = None,
    ) -> None:
        payload: dict[str, Any] = {
            "sessionId": session_id,
            "planUri": plan_uri,
            "name": name,
        }
        if chat_id is not None:
            payload["chatId"] = chat_id
        if tool_call_id:
            payload["toolCallId"] = tool_call_id
        if todos:
            payload["todos"] = todos
        await self._on_notification("pantheon/plan_link", payload)

    def recent_plan_uri(self, session_id: str | None = None) -> str | None:
        """Best-effort plan path under WORKSPACE/.cursor/plans from recent events."""
        plans_dir = plans_dir_for_workspace(self.workspace)
        for event in reversed(self._events):
            if session_id and event.get("sessionId") not in {None, session_id}:
                continue
            texts: list[str] = []
            for key in ("text", "planUri", "path", "output", "input"):
                value = event.get(key)
                if isinstance(value, str) and value.strip():
                    texts.append(value)
            found = extract_plan_uri(
                event,
                event.get("planUri"),
                event.get("path"),
                event.get("output"),
                event.get("input"),
                event.get("raw"),
                *texts,
            )
            candidates = [found] if found else []
            for text in texts:
                parsed = parse_plan_path_candidate(text)
                if parsed:
                    candidates.append(parsed)
            for candidate in candidates:
                if not candidate:
                    continue
                resolved = resolve_existing_plan_uri(candidate, plans_dir=plans_dir)
                if resolved:
                    return resolved
        return None

    async def emit_error(self, session_id: str, message: str) -> None:
        await self._on_notification(
            "pantheon/error",
            {"sessionId": session_id, "message": message},
        )

    async def start(self) -> None:
        # REMOVEME: see pantheon_cursor.acp_debug module docstring
        acp_debug("acp.start", workspace=str(self.workspace), argv0=self.argv[0] if self.argv else "")
        self._closing = False
        self.status = "starting"
        try:
            await self._spawn_and_handshake()
            self._arm_watchers()
        except Exception as exc:
            self.status = "degraded"
            self.detail = str(exc) or type(exc).__name__
            log.error("Cursor ACP startup failed (%s): %r", type(exc).__name__, exc)
            # REMOVEME: see pantheon_cursor.acp_debug module docstring
            acp_debug("acp.start_failed", errorType=type(exc).__name__, detail=self.detail)
            await self._teardown_transport()

    async def close(self) -> None:
        self._closing = True
        if self._reconnect_task and not self._reconnect_task.done():
            self._reconnect_task.cancel()
            await asyncio.gather(self._reconnect_task, return_exceptions=True)
        self._reconnect_task = None
        await self._teardown_transport()
        # Drafts never outlive the process; drop them so they can't leak.
        for session_id in [sid for sid, entry in self._sessions.items() if entry.draft]:
            self._sessions.pop(session_id, None)

    async def restart(self) -> None:
        """Stop and start ACP (e.g. after install/login)."""
        async with self._lifecycle_lock:
            was_closing = self._closing
            self._closing = True
            if self._reconnect_task and not self._reconnect_task.done():
                self._reconnect_task.cancel()
                await asyncio.gather(self._reconnect_task, return_exceptions=True)
            self._reconnect_task = None
            await self._teardown_transport()
            self._closing = was_closing
        await self.start()

    async def _spawn_and_handshake(self) -> None:
        if not self.argv:
            raise RuntimeError(
                "bundled cursor-agent missing under WORKSPACE/bin/cursor-agent "
                "(global installs are not allowed)"
            )
        # Windowed prod builds have no console; without CREATE_NO_WINDOW,
        # Windows allocates a visible console for the Cursor ACP child.
        spawn_kwargs: dict[str, Any] = {}
        if sys.platform == "win32":
            spawn_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        # Jail Cursor home under the instance workspace so plans/state stay
        # inside the sandbox FS capability boundary.
        from pantheon_cursor.cursor_setup import jailed_env

        child_env = jailed_env(self.workspace, data_dir=self.data_dir)
        self.process = await asyncio.create_subprocess_exec(
            *self.argv,
            "acp",
            cwd=self.workspace,
            env=child_env,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            limit=MAX_NDJSON_BYTES + 1,
            **spawn_kwargs,
        )
        assert self.process.stdout and self.process.stdin and self.process.stderr
        self._stderr_task = asyncio.create_task(self._log_stderr(self.process.stderr))
        self.rpc = JsonRpc(
            self.process.stdout,
            self.process.stdin,
            self._on_request,
            self._on_notification,
            on_disconnect=self._on_transport_death,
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
        # REMOVEME: see pantheon_cursor.acp_debug module docstring
        acp_debug(
            "acp.ready",
            protocolVersion=result.get("protocolVersion"),
            agentCapabilityKeys=capability_keys(self.capabilities),
        )

    def _arm_watchers(self) -> None:
        if self._watch_task and not self._watch_task.done():
            self._watch_task.cancel()
        if self.process is not None:
            self._watch_task = asyncio.create_task(
                self._watch_process(self.process), name="acp-process-watch"
            )

    async def _watch_process(self, process: asyncio.subprocess.Process) -> None:
        try:
            code = await process.wait()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self._on_transport_death(exc)
            return
        if self._closing or self.process is not process:
            return
        self._on_transport_death(AcpError(f"ACP process exited (code={code})"))

    def _on_transport_death(self, exc: BaseException) -> None:
        if self._closing:
            return
        if self._reconnect_task and not self._reconnect_task.done():
            return
        reason = str(exc) or type(exc).__name__
        self._reconnect_task = asyncio.create_task(
            self._handle_disconnect(reason), name="acp-reconnect"
        )

    async def _handle_disconnect(self, reason: str) -> None:
        async with self._lifecycle_lock:
            if self._closing:
                return
            if self.status == "degraded":
                return
            log.error("Cursor ACP transport lost: %s", reason)
            # REMOVEME: see pantheon_cursor.acp_debug module docstring
            acp_debug("acp.transport", reason="disconnected", detail=reason)
            self.status = "reconnecting"
            self.detail = reason
            await self._fail_active_prompt(reason)
            await self._teardown_transport()

        for attempt, delay in enumerate(RECONNECT_DELAYS_SECONDS, start=1):
            if self._closing:
                return
            # REMOVEME: see pantheon_cursor.acp_debug module docstring
            acp_debug("acp.reconnect_attempt", attempt=attempt, delaySeconds=delay)
            await asyncio.sleep(delay)
            if self._closing:
                return
            try:
                async with self._lifecycle_lock:
                    if self._closing:
                        return
                    await self._spawn_and_handshake()
                    self._arm_watchers()
                await self.rehydrate_sessions()
                return
            except Exception as exc:
                self.detail = str(exc) or type(exc).__name__
                log.error(
                    "Cursor ACP reconnect attempt %s failed (%s): %r",
                    attempt,
                    type(exc).__name__,
                    exc,
                )
                await self._teardown_transport()

        if not self._closing:
            self.status = "degraded"
            self.detail = self.detail or reason
            # REMOVEME: see pantheon_cursor.acp_debug module docstring
            acp_debug("acp.degraded", detail=self.detail)

    async def _teardown_transport(self) -> None:
        if self._watch_task and not self._watch_task.done():
            self._watch_task.cancel()
            await asyncio.gather(self._watch_task, return_exceptions=True)
        self._watch_task = None
        rpc = self.rpc
        self.rpc = None
        if rpc:
            await rpc.close()
        if self._stderr_task:
            self._stderr_task.cancel()
            await asyncio.gather(self._stderr_task, return_exceptions=True)
        self._stderr_task = None
        process = self.process
        self.process = None
        if process and process.returncode is None:
            process.terminate()
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(process.wait(), 5)
            if process.returncode is None:
                process.kill()
                await process.wait()

    async def _fail_active_prompt(self, reason: str) -> None:
        session_id = self._active_prompt_session_id
        task = self._active_prompt_task
        if task and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        if session_id:
            with contextlib.suppress(Exception):
                await self._on_notification(
                    "pantheon/error",
                    {"sessionId": session_id, "message": reason},
                )
            with contextlib.suppress(Exception):
                await self._emit_prompt_complete(
                    session_id, {"stopReason": "error"}, error="transport"
                )

    async def rehydrate_sessions(self) -> None:
        """Reload indexed sessions into the merge store after ACP restart."""
        provider = self.list_rehydrate_session_ids
        if provider is None:
            return
        try:
            session_ids = await provider()
        except Exception:
            log.exception("failed listing sessions for ACP rehydrate")
            return
        for session_id in session_ids:
            if self.is_draft(session_id):
                continue
            try:
                result = await self._session_load_rpc(session_id)
                state = self._entry(session_id).state
                if isinstance(result, dict):
                    merge_session_state(state, result)
                # REMOVEME: see pantheon_cursor.acp_debug module docstring
                acp_debug("acp.session_rehydrate", sessionId=session_id, ok=True)
            except Exception as exc:
                log.warning("ACP rehydrate failed for %s: %s", session_id, exc)
                # REMOVEME: see pantheon_cursor.acp_debug module docstring
                acp_debug(
                    "acp.session_rehydrate",
                    sessionId=session_id,
                    ok=False,
                    error=type(exc).__name__,
                )

    def _ready(self) -> JsonRpc:
        if self.status != "ready" or self.rpc is None:
            raise AcpUnavailable(self.status, self.detail or "Cursor ACP is unavailable")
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
            # REMOVEME: see pantheon_cursor.acp_debug module docstring
            acp_debug("acp.session_new", sessionId=result.get("sessionId"), path="new")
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
        # Cold transcript must use resync_session_history — not this cache path.
        entry = self._sessions.get(session_id)
        if entry is not None:
            # REMOVEME: see pantheon_cursor.acp_debug module docstring
            acp_debug("acp.session_load", sessionId=session_id, path="cache")
            return entry.state
        result = await self._session_load_rpc(session_id)
        state = self._entry(session_id).state
        if isinstance(result, dict):
            merge_session_state(state, result)
        # REMOVEME: see pantheon_cursor.acp_debug module docstring
        acp_debug("acp.session_load", sessionId=session_id, path="rpc")
        return state

    async def _session_load_rpc(self, session_id: str) -> Any:
        return await self._ready().request(
            "session/load",
            {
                "sessionId": session_id,
                "cwd": str(self.workspace),
                "mcpServers": self._supported_mcp_servers(),
            },
        )

    async def resync_session_history(self, session_id: str) -> list[dict[str, Any]]:
        """Pull Cursor session history into the retained buffer and return it.

        Always asks Cursor via ``session/load`` (even when the session is already
        cached locally). On rejection (active session), keeps the live retained
        mirror. On success, replaces prior events for this session with Cursor's
        replay when that replay is at least as rich; a sparse load must not wipe
        a longer live mirror.
        """
        watermark = len(self._events)
        prior_for_session = [
            event
            for event in list(self._events)
            if event.get("sessionId") == session_id
        ]
        try:
            result = await self._session_load_rpc(session_id)
        except RpcError as exc:
            # REMOVEME: see pantheon_cursor.acp_debug module docstring
            acp_debug(
                "acp.session_resync",
                sessionId=session_id,
                path="rejected",
                error=str(exc),
            )
            return self.retained_transcript(session_id)

        state = self._entry(session_id).state
        if isinstance(result, dict):
            merge_session_state(state, result)

        before = list(self._events)[:watermark]
        after = list(self._events)[watermark:]
        other_before = [event for event in before if event.get("sessionId") != session_id]
        load_for_session = [
            event for event in after if event.get("sessionId") in {None, session_id}
        ]

        if prior_for_session and self._message_count(load_for_session) < self._message_count(
            prior_for_session
        ):
            # Sparse Cursor replay — keep the longer mirror and append load-time
            # events (may briefly duplicate first/last; better than data loss).
            # REMOVEME: see pantheon_cursor.acp_debug module docstring
            acp_debug(
                "acp.session_resync",
                sessionId=session_id,
                path="keep_retained",
                priorMessages=self._message_count(prior_for_session),
                loadMessages=self._message_count(load_for_session),
            )
            self._events = deque(other_before + prior_for_session + after, maxlen=1000)
            return self.retained_transcript(session_id)

        # REMOVEME: see pantheon_cursor.acp_debug module docstring
        acp_debug("acp.session_resync", sessionId=session_id, path="rpc")
        self._events = deque(other_before + after, maxlen=1000)
        return self.retained_transcript(session_id)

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
        # REMOVEME: see pantheon_cursor.acp_debug module docstring
        acp_debug("acp.prompt_schedule", sessionId=session_id)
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
                    await self._emit_prompt_complete(
                        session_id,
                        {"stopReason": "error"},
                        error=type(exc).__name__,
                    )
        finally:
            self._active_prompt_task = None
            if self._active_prompt_session_id == session_id:
                self._active_prompt_session_id = None

    async def cancel(self, session_id: str) -> None:
        """Hard-stop the in-flight turn for this session."""
        await self._ready().notify("session/cancel", {"sessionId": session_id})
        task = self._active_prompt_task
        active_for_session = self._active_prompt_session_id == session_id
        if task and not task.done() and active_for_session:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        elif not self._prompt_lock.locked() or not active_for_session:
            await self._emit_prompt_complete(session_id, {"stopReason": "cancelled"})

    async def set_config(self, session_id: str, config_id: str, value: Any) -> dict[str, Any]:
        result = await self._ready().request(
            "session/set_config_option",
            {"sessionId": session_id, "configId": config_id, "value": value},
        )
        state = self._entry(session_id).state
        if isinstance(result, dict):
            merge_session_state(state, result)
        return dict(state)

    async def set_mode(self, session_id: str, mode_id: str) -> dict[str, Any]:
        # REMOVEME: see pantheon_cursor.acp_debug module docstring
        acp_debug("acp.set_mode", sessionId=session_id, modeId=mode_id, source="client")
        entry = self._entry(session_id)
        previous_mode: str | None = None
        modes = entry.state.get("modes")
        if isinstance(modes, dict) and modes.get("currentModeId") is not None:
            previous_mode = str(modes["currentModeId"])
        apply_mode_id(entry.state, mode_id)
        try:
            result = await self._ready().request(
                "session/set_mode", {"sessionId": session_id, "modeId": mode_id}
            )
            if isinstance(result, dict):
                merge_session_state(entry.state, result)
            apply_mode_id(entry.state, mode_id)
            return dict(entry.state)
        except RpcError as exc:
            if exc.code == -32601:
                return await self.set_config(session_id, "mode", mode_id)
            if previous_mode is not None:
                apply_mode_id(entry.state, previous_mode)
            raise
        except Exception:
            if previous_mode is not None:
                apply_mode_id(entry.state, previous_mode)
            raise

    def _inject_active_session_id(self, params: dict[str, Any]) -> dict[str, Any]:
        """Stamp the in-flight prompt session when Cursor omits sessionId."""
        session_id = params.get("sessionId")
        if isinstance(session_id, str) and session_id:
            return params
        active = self._active_prompt_session_id
        if not active:
            return params
        return {**params, "sessionId": active}

    async def _on_request(self, method: str, params: dict[str, Any]) -> Any:
        if method in {
            "session/request_permission",
            "cursor/ask_question",
            "cursor/create_plan",
        }:
            params = self._inject_active_session_id(params)
            # REMOVEME: see pantheon_cursor.acp_debug module docstring
            acp_debug("acp.client_request", **summarize_client_request(method, params))
            return await self.hitl_handler(method, params)
        raise AcpError(f"unsupported ACP request: {method}")

    async def _on_notification(self, method: str, params: dict[str, Any]) -> None:
        params = self._inject_active_session_id(params)
        event = normalize_event(method, params)
        session_id = event.get("sessionId")
        if isinstance(session_id, str) and event.get("type") == "config":
            state = self._entry(session_id).state
            patch: dict[str, Any] = {}
            if isinstance(event.get("configOptions"), list):
                patch["configOptions"] = event["configOptions"]
            if event.get("modeId") is not None:
                # REMOVEME: see pantheon_cursor.acp_debug module docstring
                acp_debug(
                    "acp.mode_update",
                    sessionId=session_id,
                    modeId=event.get("modeId"),
                    source="agent",
                )
                patch["modeId"] = event["modeId"]
            merge_session_state(state, patch)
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
