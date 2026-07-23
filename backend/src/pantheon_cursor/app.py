from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import sys
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from .acp import AcpClient, AcpError
from .acp.process import PromptConflict
from .acp.rpc import RpcError
from .auth import require_proxy_secret
from .chat_title import is_default_chat_title, title_from_prompt
from .config import Settings
from .hub import HubClient, HubError
from .hitl_payload import (
    hitl_summary,
    is_read_only_permission,
    permission_allow_once_option_id,
)
from .hitl_registry import HitlRegistry
from .mcp import NotifyMcp
from .session_index import SessionIndex, SessionRecord
from .workspace import Workspace, WorkspaceError

logger = logging.getLogger(__name__)

SSE_PING_INTERVAL = 15.0
TERMINAL_EVENT_TYPES = frozenset({"stop", "error"})


def _package_root() -> Path | None:
    configured = os.environ.get("PANTHEON_AGENT_PACKAGE_ROOT", "").strip()
    if configured:
        root = Path(configured).expanduser().resolve()
        if (root / "docs").is_dir() or (root / "manifest.json").is_file():
            return root

    if getattr(sys, "frozen", False):
        executable_dir = Path(sys.executable).resolve().parent
        candidates = (executable_dir.parent, executable_dir)
    else:
        # backend/src/pantheon_cursor/app.py -> package root
        candidates = (Path(__file__).resolve().parents[3],)

    for candidate in candidates:
        if (candidate / "docs").is_dir() or (candidate / "manifest.json").is_file():
            return candidate
    return None


def write_openapi_file(app: FastAPI) -> Path | None:
    root = _package_root()
    if root is None:
        return None
    out = root / "docs" / "openapi.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(app.openapi(), indent=2) + "\n", encoding="utf-8")
    return out

# Draft sessions are real ACP sessions that are not yet persisted as chats.
# They are cleaned up by the client on clean transitions, and by the server as
# a safety net for crashed/closed clients.
DRAFT_SWEEP_INTERVAL_SECONDS = 60.0
DRAFT_MAX_AGE_SECONDS = 30 * 60.0


def sse_ping_frame() -> str:
    """SSE data heartbeat so proxies see real traffic during silence."""
    return f"data: {json.dumps({'type': 'ping'}, separators=(',', ':'))}\n\n"


def sse_data_frame(event: dict[str, Any]) -> str:
    return f"data: {json.dumps(event, separators=(',', ':'))}\n\n"


def is_terminal_event(event: dict[str, Any]) -> bool:
    return event.get("type") in TERMINAL_EVENT_TYPES


async def _anext_or_end(iterator: Any) -> dict[str, Any] | None:
    try:
        return await iterator.__anext__()
    except StopAsyncIteration:
        return None


async def _stream_subscribe_with_ping(
    subscribe: Any,
    *,
    end_on_terminal: bool = False,
) -> Any:
    """Yield SSE frames with keepalive that does not cancel the subscriber.

    Race next event vs sleep. On timer: emit ping and leave the event waiter
    running. On terminal (when enabled): emit then end the HTTP body.
    """
    iterator = subscribe.__aiter__()
    next_event: asyncio.Task[dict[str, Any] | None] = asyncio.create_task(_anext_or_end(iterator))
    try:
        while True:
            timer = asyncio.create_task(asyncio.sleep(SSE_PING_INTERVAL))
            done, _pending = await asyncio.wait(
                {next_event, timer},
                return_when=asyncio.FIRST_COMPLETED,
            )
            if next_event not in done:
                # Timer won — do not cancel next_event.
                yield sse_ping_frame()
                continue

            timer.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await timer

            event = next_event.result()
            if event is None:
                break
            yield sse_data_frame(event)
            if end_on_terminal and is_terminal_event(event):
                break
            next_event = asyncio.create_task(_anext_or_end(iterator))
    finally:
        if not next_event.done():
            next_event.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await next_event
        with contextlib.suppress(Exception):
            await iterator.aclose()


class ChatCreate(BaseModel):
    title: str = Field(default="New chat", min_length=1, max_length=200)


class ChatRename(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class PromptBody(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    text: str = Field(alias="prompt", min_length=1, max_length=1_000_000)


class ConfigBody(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    config_id: str = Field(alias="optionId")
    value: Any


class ModeBody(BaseModel):
    mode_id: str = Field(alias="modeId")


class FileWrite(BaseModel):
    path: str | None = None
    content: str


class ResolveBody(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    answer: Any = Field(alias="resolution")


def _now() -> str:
    return datetime.now(UTC).isoformat()


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or Settings.from_env()
    index = SessionIndex(resolved.data_dir)
    workspace = Workspace(resolved.workspace)
    hub = HubClient(resolved.hub_url, resolved.hub_token, resolved.instance_id)
    mcp = NotifyMcp(resolved.port)
    acp_holder: dict[str, AcpClient] = {}
    hitl_registry = HitlRegistry()

    async def handle_hitl(method: str, params: dict[str, Any]) -> Any:
        if method == "session/request_permission" and is_read_only_permission(params):
            return {
                "outcome": {
                    "outcome": "selected",
                    "optionId": permission_allow_once_option_id(params),
                }
            }
        breakpoint_id = f"cursor_{uuid.uuid4().hex}"
        headline = {
            "session/request_permission": "Cursor requests permission",
            "cursor/ask_question": "Cursor asks a question",
            "cursor/create_plan": "Cursor proposes a plan",
        }[method]
        summary = hitl_summary(method, params)
        session_id = params.get("sessionId") if isinstance(params.get("sessionId"), str) else None
        chat_id: str | None = None
        if session_id:
            record = await index.get_by_session(session_id)
            if record is not None:
                chat_id = record.chat_id
        payload = {"method": method, **params}
        if chat_id is not None:
            payload["chatId"] = chat_id
        pending_item: dict[str, Any] = {
            "breakpointId": breakpoint_id,
            "id": breakpoint_id,
            "kind": {
                "session/request_permission": "permission",
                "cursor/ask_question": "question",
                "cursor/create_plan": "plan",
            }.get(method, method),
            "title": headline,
            "message": summary,
            "payload": payload,
            "options": payload.get("options"),
            "questions": payload.get("questions"),
        }
        if session_id:
            pending_item["sessionId"] = session_id
        if chat_id is not None:
            pending_item["chatId"] = chat_id
        if payload.get("plan") is not None:
            pending_item["plan"] = payload.get("plan")
        future = hitl_registry.register(breakpoint_id, pending_item)
        hub_configured = bool(resolved.hub_url)
        if hub_configured:
            try:
                await hub.create_interrupt(
                    {
                        "breakpointId": breakpoint_id,
                        "urgency": "HIGH",
                        "headline": headline,
                        "summary": summary,
                        "payloadContext": payload,
                        "interactiveFormSchema": {"fields": []},
                    }
                )
            except HubError as exc:
                logger.warning("HITL hub unavailable (%s), using local resolve bridge", exc)
                hub_configured = False
        if session_id and "acp" in acp_holder:
            emit_params = dict(params)
            if chat_id is not None:
                emit_params["chatId"] = chat_id
            await acp_holder["acp"].emit_hitl(
                session_id,
                breakpoint_id,
                method,
                emit_params,
                title=headline,
                message=summary,
            )
        waiters: list[asyncio.Task[Any]] = [asyncio.create_task(future)]
        if hub_configured:
            waiters.append(asyncio.create_task(hub.wait(breakpoint_id)))
        done, pending = await asyncio.wait(waiters, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        resolution = next(iter(done)).result()
        hitl_registry.discard(breakpoint_id)
        if isinstance(resolution, dict) and "outcome" in resolution:
            return resolution
        if method == "session/request_permission":
            option_id = resolution.get("optionId") if isinstance(resolution, dict) else None
            return {
                "outcome": (
                    {"outcome": "selected", "optionId": option_id}
                    if option_id is not None
                    else {"outcome": "cancelled"}
                )
            }
        if method == "cursor/ask_question":
            raw_answers = resolution.get("answers", {}) if isinstance(resolution, dict) else {}
            if not isinstance(raw_answers, dict):
                return {"outcome": {"outcome": "cancelled"}}
            answers = []
            for question_id, selected in raw_answers.items():
                selected_ids = selected if isinstance(selected, list) else [selected]
                answers.append(
                    {
                        "questionId": str(question_id),
                        "selectedOptionIds": [str(value) for value in selected_ids if value != ""],
                    }
                )
            return {"outcome": {"outcome": "answered", "answers": answers}}
        decision = resolution.get("decision") if isinstance(resolution, dict) else None
        if decision == "accepted":
            return {
                "outcome": {
                    "outcome": "accepted",
                    "planUri": f"pantheon://plans/{breakpoint_id}",
                }
            }
        if decision == "rejected":
            return {
                "outcome": {
                    "outcome": "rejected",
                    "reason": str(resolution.get("reason") or "Rejected by operator"),
                }
            }
        return {"outcome": {"outcome": "cancelled"}}

    async def track_event(event: dict[str, Any]) -> None:
        if event.get("type") not in {"plan", "todos"}:
            return
        session_id = event.get("sessionId")
        for record in await index.list():
            if record.session_id != session_id:
                continue
            if event["type"] == "plan":
                record.latest_plan = {"plan": event.get("plan")}
            else:
                record.latest_todos = event.get("todos") or []
            record.updated_at = _now()
            await index.put(record)
            break

    acp = AcpClient(
        resolved.cursor_argv,
        resolved.workspace,
        handle_hitl,
        [mcp.acp_config()],
        track_event,
    )
    acp_holder["acp"] = acp

    async def start_acp() -> None:
        await acp.start()
        if acp.status != "ready" or await index.list():
            return
        try:
            sessions = await acp.list_sessions()
        except (AcpError, RpcError) as exc:
            logger.warning("Cursor session discovery unavailable: %s", exc)
            return
        for order, session in enumerate(sessions):
            session_id = session.get("sessionId")
            if not isinstance(session_id, str) or not session_id:
                continue
            await index.put(
                SessionRecord(
                    session_id=session_id,
                    chat_id=str(uuid.uuid4()),
                    title=str(session.get("title") or "Cursor chat"),
                    order=order,
                    workspace=str(session.get("cwd") or resolved.workspace),
                    updated_at=str(session.get("updatedAt") or _now()),
                )
            )

    async def sweep_drafts_loop() -> None:
        while True:
            await asyncio.sleep(DRAFT_SWEEP_INTERVAL_SECONDS)
            try:
                acp.sweep_drafts(DRAFT_MAX_AGE_SECONDS)
            except Exception:  # pragma: no cover - defensive; keep the loop alive
                logger.exception("draft sweep failed")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await index.load()
        await start_acp()
        sweep_task = asyncio.create_task(sweep_drafts_loop(), name="draft-sweep")
        try:
            yield
        finally:
            sweep_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await sweep_task
            await acp.close()
            await hub.close()

    app = FastAPI(title="Pantheon Cursor Backend", version="0.1.0", lifespan=lifespan)
    app.state.settings = resolved
    app.state.index = index
    app.state.workspace = workspace
    app.state.hub = hub
    app.state.acp = acp
    app.include_router(mcp.router)

    @app.exception_handler(WorkspaceError)
    async def workspace_error(_: Request, exc: WorkspaceError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=400)

    @app.exception_handler(PromptConflict)
    async def prompt_conflict(_: Request, exc: PromptConflict) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.exception_handler(AcpError)
    async def acp_error(_: Request, exc: AcpError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=503)

    @app.exception_handler(RpcError)
    async def rpc_error(_: Request, exc: RpcError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=503)

    @app.exception_handler(HubError)
    async def hub_error(_: Request, exc: HubError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=502)

    api = APIRouter(prefix="/api/v1")

    @api.get("/health")
    async def health() -> dict[str, Any]:
        return {
            "instanceId": resolved.instance_id,
            "instanceNickname": resolved.instance_nickname,
            "agentId": resolved.agent_id,
            "status": acp.status,
            "acp": {
                "status": acp.status,
                "detail": acp.detail,
                "promptActive": acp.prompt_active,
                "lastStderr": acp.last_stderr,
            },
            "workspace": str(resolved.workspace),
        }

    protected = APIRouter(dependencies=[Depends(require_proxy_secret)])

    @protected.get("/chats")
    async def list_chats() -> list[dict[str, Any]]:
        return [_chat_json(item) for item in await index.list()]

    @protected.post("/chats", status_code=201)
    async def create_chat(body: ChatCreate) -> dict[str, Any]:
        result = await acp.new_session()
        session_id = result.get("sessionId") if isinstance(result, dict) else None
        if not session_id:
            raise AcpError("ACP did not return a session id")
        records = await index.list()
        record = SessionRecord(
            session_id=str(session_id),
            chat_id=str(uuid.uuid4()),
            title=body.title,
            order=max((item.order for item in records), default=-1) + 1,
            workspace=str(resolved.workspace),
            updated_at=_now(),
        )
        await index.put(record)
        return _chat_json(record)

    async def record_or_404(chat_id: str) -> SessionRecord:
        record = await index.get(chat_id)
        if record is None:
            raise HTTPException(404, "chat not found")
        return record

    def _chat_json(record: SessionRecord) -> dict[str, Any]:
        return {"id": record.chat_id, **record.json()}

    @protected.patch("/chats/{chat_id}")
    async def rename_chat(chat_id: str, body: ChatRename) -> dict[str, Any]:
        record = await record_or_404(chat_id)
        record.title = body.title
        record.updated_at = _now()
        await index.put(record)
        return _chat_json(record)

    @protected.delete("/chats/{chat_id}", status_code=204)
    async def delete_chat(chat_id: str) -> None:
        record = await index.get(chat_id)
        if record is None:
            raise HTTPException(404, "chat not found")
        cancelled = {"outcome": {"outcome": "cancelled"}}
        for pending in hitl_registry.pending_for_chat(chat_id, record.session_id):
            breakpoint_id = str(pending.get("breakpointId") or pending.get("id") or "")
            if not breakpoint_id:
                continue
            hitl_registry.resolve(breakpoint_id, cancelled)
            with contextlib.suppress(HubError):
                await hub.resolve(breakpoint_id, cancelled)
        with contextlib.suppress(Exception):
            await acp.cancel(record.session_id)
        await index.delete(chat_id)

    @protected.post("/chats/{chat_id}/load")
    async def load_chat(chat_id: str) -> Any:
        record = await record_or_404(chat_id)
        return await acp.load_session(record.session_id)

    @protected.get("/chats/{chat_id}/transcript")
    async def chat_transcript(chat_id: str) -> dict[str, Any]:
        """Retained transcript snapshot + running startup hint (not authoritative)."""
        record = await record_or_404(chat_id)
        return {
            "chatId": record.chat_id,
            "sessionId": record.session_id,
            "running": acp.prompt_running_for(record.session_id),
            "events": acp.retained_transcript(record.session_id),
        }

    @protected.post("/chats/{chat_id}/prompt", status_code=202)
    async def prompt(chat_id: str, body: PromptBody) -> dict[str, bool]:
        record = await record_or_404(chat_id)
        try:
            await acp.schedule_prompt(record.session_id, body.text)
        except PromptConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        record.updated_at = _now()
        if is_default_chat_title(record.title):
            record.title = title_from_prompt(body.text)
        await index.put(record)
        return {"accepted": True}

    @protected.post("/chats/{chat_id}/cancel", status_code=202)
    async def cancel(chat_id: str) -> dict[str, bool]:
        record = await record_or_404(chat_id)
        await acp.cancel(record.session_id)
        return {"accepted": True}

    @protected.post("/chats/{chat_id}/config")
    async def config(chat_id: str, body: ConfigBody) -> Any:
        record = await record_or_404(chat_id)
        return await acp.set_config(record.session_id, body.config_id, body.value)

    @protected.post("/chats/{chat_id}/mode")
    async def mode(chat_id: str, body: ModeBody) -> Any:
        record = await record_or_404(chat_id)
        return await acp.set_mode(record.session_id, body.mode_id)

    def draft_or_404(session_id: str) -> None:
        if not acp.is_draft(session_id):
            raise HTTPException(404, "draft session not found")

    @protected.post("/drafts", status_code=201)
    async def create_draft() -> Any:
        return await acp.new_draft_session()

    @protected.post("/drafts/{session_id}/config")
    async def draft_config(session_id: str, body: ConfigBody) -> Any:
        draft_or_404(session_id)
        return await acp.set_config(session_id, body.config_id, body.value)

    @protected.post("/drafts/{session_id}/mode")
    async def draft_mode(session_id: str, body: ModeBody) -> Any:
        draft_or_404(session_id)
        return await acp.set_mode(session_id, body.mode_id)

    @protected.post("/drafts/{session_id}/promote", status_code=201)
    async def promote_draft(session_id: str, body: ChatCreate) -> dict[str, Any]:
        draft_or_404(session_id)
        records = await index.list()
        record = SessionRecord(
            session_id=session_id,
            chat_id=str(uuid.uuid4()),
            title=body.title,
            order=max((item.order for item in records), default=-1) + 1,
            workspace=str(resolved.workspace),
            updated_at=_now(),
        )
        await index.put(record)
        acp.promote_draft(session_id)
        return _chat_json(record)

    @protected.delete("/drafts/{session_id}", status_code=204)
    async def delete_draft(session_id: str) -> None:
        draft_or_404(session_id)
        acp.discard_session(session_id)

    @protected.get("/events")
    async def events() -> StreamingResponse:
        async def stream():
            async for frame in _stream_subscribe_with_ping(acp.subscribe()):
                yield frame

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @protected.get("/chats/{chat_id}/events")
    async def chat_events(chat_id: str) -> StreamingResponse:
        """Turn-scoped SSE: replay → live → close immediately after terminal."""
        record = await record_or_404(chat_id)

        async def stream():
            try:
                await acp.load_session(record.session_id)
            except (AcpError, RpcError) as exc:
                yield sse_data_frame(
                    {
                        "type": "error",
                        "sessionId": record.session_id,
                        "content": str(exc),
                    }
                )
                return
            async for frame in _stream_subscribe_with_ping(
                acp.subscribe(record.session_id),
                end_on_terminal=True,
            ):
                yield frame

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @protected.get("/config")
    async def capabilities(chatId: str | None = None) -> dict[str, Any]:
        del chatId
        return acp.capabilities

    @protected.get("/files")
    async def files(pattern: str = Query("*"), path: str = Query("")) -> dict[str, Any]:
        paths = await workspace.list(pattern)
        return {"entries": await workspace.entries(path), "files": paths}

    @protected.get("/files/search")
    async def search_files(
        query: str | None = None, q: str | None = None, pattern: str = Query("*")
    ) -> dict[str, Any]:
        term = query or q or ""
        matches = await workspace.search(term, pattern)
        unique = dict.fromkeys(str(item["path"]) for item in matches)
        entries = [{"path": path, "name": path.split("/")[-1], "type": "file"} for path in unique]
        return {"matches": matches, "entries": entries}

    @protected.get("/files/content")
    async def read_file(path: str) -> dict[str, str]:
        return {"path": path, "content": await workspace.read(path)}

    @protected.put("/files/content")
    async def write_file(body: FileWrite, path: str | None = None) -> dict[str, Any]:
        target = path or body.path
        if not target:
            raise HTTPException(422, "path is required")
        await workspace.write(target, body.content)
        return {"path": target, "content": body.content, "written": True}

    @protected.get("/hitl/active")
    async def active_hitl(
        mfe_session: str | None = Header(default=None, alias="X-Pantheon-Mfe-Session"),
    ) -> dict[str, Any]:
        items = []
        seen: set[str] = set()
        for item in await hub.active(mfe_session):
            payload = item.get("payloadContext") or {}
            method = payload.get("method")
            session_id = payload.get("sessionId")
            chat_id = payload.get("chatId")
            if not chat_id and isinstance(session_id, str):
                record = await index.get_by_session(session_id)
                if record is not None:
                    chat_id = record.chat_id
            enriched: dict[str, Any] = {
                **item,
                "id": item.get("breakpointId"),
                "kind": {
                    "session/request_permission": "permission",
                    "cursor/ask_question": "question",
                    "cursor/create_plan": "plan",
                }.get(method, method),
                "title": item.get("headline"),
                "message": item.get("summary"),
                "payload": payload,
                "options": payload.get("options"),
                "questions": payload.get("questions"),
            }
            if isinstance(session_id, str):
                enriched["sessionId"] = session_id
            if chat_id is not None:
                enriched["chatId"] = chat_id
            if payload.get("plan") is not None:
                enriched["plan"] = payload.get("plan")
            item_id = str(enriched.get("id") or "")
            if item_id:
                seen.add(item_id)
            items.append(enriched)
        for pending in hitl_registry.pending():
            pending_id = str(pending.get("id") or pending.get("breakpointId") or "")
            if pending_id and pending_id not in seen:
                items.append(pending)
                seen.add(pending_id)
        return {"items": items}

    @protected.post("/hitl/{interrupt_id}/resolve")
    async def resolve_hitl(
        interrupt_id: str,
        body: ResolveBody,
        mfe_session: str | None = Header(default=None, alias="X-Pantheon-Mfe-Session"),
    ) -> JSONResponse:
        if hitl_registry.resolve(interrupt_id, body.answer):
            logger.info("HITL resolved locally for %s", interrupt_id)
            with contextlib.suppress(HubError):
                await hub.resolve(interrupt_id, body.answer, mfe_session)
        else:
            try:
                await hub.resolve(interrupt_id, body.answer, mfe_session)
            except HubError as exc:
                logger.warning("HITL resolve failed for %s: %s", interrupt_id, exc)
                raise HTTPException(status_code=404, detail="Unknown HITL interrupt") from exc
        return JSONResponse(content=None, status_code=204)

    api.include_router(protected)
    app.include_router(api)
    written = write_openapi_file(app)
    if written is not None:
        logger.info("Wrote OpenAPI schema to %s", written)
    return app
