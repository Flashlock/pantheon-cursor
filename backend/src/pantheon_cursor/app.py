from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from .acp import AcpClient, AcpError, AcpUnavailable
from .acp.process import PromptConflict
from .acp.rpc import RpcError
# REMOVEME: see pantheon_cursor.acp_debug module docstring
from .acp_debug import acp_debug, configure_acp_debug, summarize_hitl_outcome
from .auth import require_proxy_secret
from .chat_title import is_default_chat_title, title_from_prompt
from .config import Settings
from .cursor_runtime import package_root_from_env, plans_dir_for_workspace
from .cursor_setup import (
    CursorSetupError,
    LoginSession,
    delete_api_key,
    install_runtime,
    run_logout,
    setup_is_ready,
    setup_status,
    start_login,
    workspace_cli_argv,
    write_api_key,
)
from .hub import HubClient, HubError
from .hitl_payload import (
    hitl_summary,
    is_read_only_permission,
    permission_allow_once_option_id,
)
from .hitl_resolve import (
    HubInterruptError,
    hub_items_for_chat,
    raise_hub_interrupt,
    resolve_hub_interrupt,
)
from .plan_contract import accepted_create_plan_outcome, resolve_create_plan
from .plan_file import PlanFileError, read_plan_file
from .plan_recover import coerce_plan_uri, find_recent_plan_uri
from .mcp import NotifyMcp
from .operator_question import (
    OperatorQuestionError,
    format_ask_question_acp_outcome,
    raise_operator_question,
    validate_questions,
)
from .session_index import SessionIndex, SessionRecord
from .workspace import Workspace, WorkspaceError

logger = logging.getLogger(__name__)

SSE_PING_INTERVAL = 15.0
TERMINAL_EVENT_TYPES = frozenset({"stop", "error"})


def write_openapi_file(app: FastAPI) -> Path | None:
    root = package_root_from_env()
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
    running. On terminal (when enabled): emit then end the HTTP body, but only
    after ``stream_ready`` so historical stop/error in replay does not EOF the
    turn stream before live events.
    """
    iterator = subscribe.__aiter__()
    next_event: asyncio.Task[dict[str, Any] | None] = asyncio.create_task(_anext_or_end(iterator))
    # Historical replay may include prior stop/error; only end after stream_ready.
    live = False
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
            if event.get("type") == "stream_ready":
                live = True
            yield sse_data_frame(event)
            if end_on_terminal and live and is_terminal_event(event):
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


class FileRename(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    from_path: str = Field(alias="fromPath")
    to_path: str = Field(alias="toPath")


class ResolveBody(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    answer: Any = Field(alias="resolution")


class ApiKeyBody(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    api_key: str = Field(alias="apiKey", min_length=1)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or Settings.from_env()
    # REMOVEME: see pantheon_cursor.acp_debug module docstring
    configure_acp_debug(resolved.data_dir)
    index = SessionIndex(resolved.data_dir)
    workspace = Workspace(resolved.workspace)
    hub = HubClient(resolved.hub_url, resolved.hub_token, resolved.instance_id)
    mcp = NotifyMcp(resolved.port)
    acp_holder: dict[str, AcpClient] = {}

    async def handle_hitl(method: str, params: dict[str, Any]) -> Any:
        if method == "session/request_permission" and is_read_only_permission(params):
            return {
                "outcome": {
                    "outcome": "selected",
                    "optionId": permission_allow_once_option_id(params),
                }
            }
        session_id = params.get("sessionId") if isinstance(params.get("sessionId"), str) else None
        chat_id: str | None = None
        if session_id:
            record = await index.get_by_session(session_id)
            if record is not None:
                chat_id = record.chat_id

        # create_plan → always accept; emit plan_link from path hint or local disk.
        if method == "cursor/create_plan":
            view = resolve_create_plan(params)
            link_session = view.session_id or session_id
            plan_uri: str | None = None
            if "acp" in acp_holder:
                acp = acp_holder["acp"]
                plans_dir = plans_dir_for_workspace(acp.workspace)
                if view.plan_uri:
                    plan_uri = coerce_plan_uri(view.plan_uri, plans_dir=plans_dir)
                    if plan_uri and not Path(plan_uri).is_file():
                        for _ in range(3):
                            await asyncio.sleep(0.1)
                            if Path(plan_uri).is_file():
                                break
                if not plan_uri:
                    plan_uri = acp.recent_plan_uri(link_session)
                if not plan_uri:
                    for _ in range(3):
                        plan_uri = find_recent_plan_uri(plans_dir, name_hint=view.name)
                        if plan_uri:
                            break
                        await asyncio.sleep(0.1)
                    if not plan_uri:
                        plan_uri = find_recent_plan_uri(plans_dir, name_hint=view.name)
            if plan_uri:
                view = replace(view, plan_uri=plan_uri)
            acp_debug(
                "acp.plan_notify",
                sessionId=link_session,
                chatId=chat_id,
                planUri=view.plan_uri,
                toolCallId=view.tool_call_id,
                emitLink="yes" if view.plan_uri and link_session else "no",
                todos=len(view.todos),
            )
            if link_session and "acp" in acp_holder and view.plan_uri:
                await acp_holder["acp"].emit_plan_link(
                    link_session,
                    plan_uri=view.plan_uri,
                    name=view.name,
                    chat_id=chat_id,
                    tool_call_id=view.tool_call_id,
                    todos=view.todos,
                )
            elif link_session and not view.plan_uri:
                acp_debug("acp.plan_link_miss", sessionId=link_session, name=view.name)
            if view.plan_uri and resolved.hub_url:
                with contextlib.suppress(HubError):
                    await hub.notify(view.name)
            result = accepted_create_plan_outcome(view)
            acp_debug(
                "acp.client_response",
                method=method,
                sessionId=link_session,
                **summarize_hitl_outcome(result),
            )
            return result

        if method == "cursor/ask_question":
            try:
                questions = validate_questions(params.get("questions"))
                summary = hitl_summary(method, params)
                emit = acp_holder["acp"].emit_hitl if "acp" in acp_holder else None
                resolution = await raise_operator_question(
                    session_id=session_id,
                    chat_id=chat_id,
                    title=params.get("title") if isinstance(params.get("title"), str) else None,
                    message=summary,
                    questions=questions,
                    hub=hub,
                    emit_hitl=emit,
                )
                result = format_ask_question_acp_outcome(resolution)
            except OperatorQuestionError as exc:
                result = {"outcome": {"outcome": "cancelled", "reason": exc.reason}}
            acp_debug(
                "acp.client_response",
                method=method,
                sessionId=session_id,
                **summarize_hitl_outcome(result),
            )
            return result

        if method != "session/request_permission":
            result = {"outcome": {"outcome": "cancelled"}}
            acp_debug(
                "acp.client_response",
                method=method,
                sessionId=session_id,
                **summarize_hitl_outcome(result),
            )
            return result

        headline = "Cursor requests permission"
        summary = hitl_summary(method, params)
        payload = {"method": method, **params}
        if chat_id is not None:
            payload["chatId"] = chat_id
        emit_params = dict(params)
        if chat_id is not None:
            emit_params["chatId"] = chat_id
        if payload.get("plan") is not None:
            emit_params["plan"] = payload.get("plan")
        emit = acp_holder["acp"].emit_hitl if "acp" in acp_holder else None
        try:
            resolution = await raise_hub_interrupt(
                hub,
                method=method,
                headline=headline,
                summary=summary,
                payload=payload,
                session_id=session_id,
                chat_id=chat_id,
                emit_hitl=emit,
                emit_params=emit_params,
            )
        except HubInterruptError as exc:
            result = {"outcome": {"outcome": "cancelled", "reason": str(exc)}}
            acp_debug(
                "acp.client_response",
                method=method,
                sessionId=session_id,
                **summarize_hitl_outcome(result),
            )
            return result
        if isinstance(resolution, dict) and "outcome" in resolution:
            result = resolution
        else:
            option_id = resolution.get("optionId") if isinstance(resolution, dict) else None
            result = {
                "outcome": (
                    {"outcome": "selected", "optionId": option_id}
                    if option_id is not None
                    else {"outcome": "cancelled"}
                )
            }
        acp_debug(
            "acp.client_response",
            method=method,
            sessionId=session_id,
            **summarize_hitl_outcome(result),
        )
        return result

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
        data_dir=resolved.data_dir,
    )
    login_session = LoginSession()

    async def list_rehydrate_session_ids() -> list[str]:
        return [record.session_id for record in await index.list()]

    acp.list_rehydrate_session_ids = list_rehydrate_session_ids
    acp_holder["acp"] = acp

    setup_cache: dict[str, Any] = {"at": 0.0, "value": None}

    async def current_setup(*, force: bool = False) -> dict[str, Any]:
        now = time.monotonic()
        cached = setup_cache.get("value")
        if (
            not force
            and isinstance(cached, dict)
            and now - float(setup_cache.get("at") or 0) < 3.0
        ):
            payload = dict(cached)
            if login_session.login_url:
                payload["loginUrl"] = login_session.login_url
            elif "loginUrl" in payload:
                payload.pop("loginUrl", None)
            return payload
        payload = await setup_status(
            resolved.workspace,
            resolved.data_dir,
            package_root=package_root_from_env(),
            login_url=login_session.login_url,
        )
        setup_cache["at"] = now
        setup_cache["value"] = dict(payload)
        return payload

    async def discover_sessions_if_empty() -> None:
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

    async def mark_setup_required(detail: str) -> None:
        acp.status = "setup_required"
        acp.detail = detail

    async def ensure_acp_for_setup(*, force_probe: bool = False) -> dict[str, Any]:
        """Start ACP only when runtime+auth are ready; otherwise stay setup_required."""
        setup = await current_setup(force=force_probe)
        if not setup_is_ready(setup):
            if acp.process is not None:
                await acp.close()
            await mark_setup_required(str(setup.get("detail") or "Complete Cursor setup"))
            return setup
        argv = workspace_cli_argv(resolved.workspace)
        if not argv:
            if acp.process is not None:
                await acp.close()
            await mark_setup_required("cursor-agent runtime missing under WORKSPACE")
            return await current_setup(force=True)
        acp.argv = argv
        if acp.status == "ready" and acp.process is not None:
            return setup
        if acp.process is not None:
            await acp.restart()
        else:
            await acp.start()
        await discover_sessions_if_empty()
        return setup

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
        await ensure_acp_for_setup(force_probe=True)
        sweep_task = asyncio.create_task(sweep_drafts_loop(), name="draft-sweep")
        try:
            yield
        finally:
            sweep_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await sweep_task
            await login_session.close()
            await acp.close()
            await hub.close()

    app = FastAPI(title="Pantheon Cursor Backend", version="0.1.0", lifespan=lifespan)
    app.state.settings = resolved
    app.state.index = index
    app.state.workspace = workspace
    app.state.hub = hub
    app.state.acp = acp
    app.state.login_session = login_session
    app.include_router(mcp.router)

    @app.exception_handler(WorkspaceError)
    async def workspace_error(_: Request, exc: WorkspaceError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=400)

    @app.exception_handler(PromptConflict)
    async def prompt_conflict(_: Request, exc: PromptConflict) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.exception_handler(AcpUnavailable)
    async def acp_unavailable(_: Request, exc: AcpUnavailable) -> JSONResponse:
        return JSONResponse(
            {
                "code": "acp_unavailable",
                "status": exc.acp_status,
                "detail": str(exc),
            },
            status_code=503,
        )

    @app.exception_handler(AcpError)
    async def acp_error(_: Request, exc: AcpError) -> JSONResponse:
        if isinstance(exc, AcpUnavailable):
            return JSONResponse(
                {
                    "code": "acp_unavailable",
                    "status": exc.acp_status,
                    "detail": str(exc),
                },
                status_code=503,
            )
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
        setup = await current_setup()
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
                "setup": {
                    "runtime": setup.get("runtime"),
                    "auth": setup.get("auth"),
                    "detail": setup.get("detail"),
                },
            },
            "workspace": str(resolved.workspace),
        }

    protected = APIRouter(dependencies=[Depends(require_proxy_secret)])

    @protected.get("/cursor/setup")
    async def get_cursor_setup() -> dict[str, Any]:
        # When browser login completes, polling this endpoint starts ACP once.
        return await ensure_acp_for_setup(force_probe=True)

    @protected.post("/cursor/install")
    async def post_cursor_install() -> dict[str, Any]:
        try:
            argv = await install_runtime(
                resolved.workspace,
                package_root=package_root_from_env(),
                data_dir=resolved.data_dir,
            )
        except CursorSetupError as exc:
            raise HTTPException(409, str(exc)) from exc
        acp.argv = argv
        return await ensure_acp_for_setup(force_probe=True)

    @protected.post("/cursor/login/start")
    async def post_cursor_login_start() -> dict[str, Any]:
        try:
            url = await start_login(
                resolved.workspace,
                resolved.data_dir,
                login_session,
                argv=workspace_cli_argv(resolved.workspace) or None,
            )
        except CursorSetupError as exc:
            raise HTTPException(400, str(exc)) from exc
        setup = await current_setup(force=True)
        return {"loginUrl": url, **setup}

    @protected.post("/cursor/login/api-key")
    async def post_cursor_login_api_key(body: ApiKeyBody) -> dict[str, Any]:
        try:
            write_api_key(resolved.data_dir, body.api_key)
        except CursorSetupError as exc:
            raise HTTPException(400, str(exc)) from exc
        await login_session.close()
        return await ensure_acp_for_setup(force_probe=True)

    @protected.post("/cursor/logout")
    async def post_cursor_logout() -> dict[str, Any]:
        await login_session.close()
        await run_logout(
            resolved.workspace,
            resolved.data_dir,
            argv=workspace_cli_argv(resolved.workspace) or None,
        )
        delete_api_key(resolved.data_dir)
        await acp.close()
        await mark_setup_required("Signed out — complete Cursor setup")
        return await current_setup(force=True)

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

    async def _cancel_hub_hitl_for_chat(chat_id: str, session_id: str | None) -> None:
        """Resolve ACTIVE Hub HITLs for this chat so waits unblock and pushes stop."""
        cancelled = {"outcome": {"outcome": "cancelled"}}
        try:
            active = await hub.active()
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"HITL hub unavailable: {exc}") from exc
        for pending in hub_items_for_chat(active, chat_id, session_id):
            breakpoint_id = str(pending.get("breakpointId") or pending.get("id") or "")
            if not breakpoint_id:
                continue
            try:
                await resolve_hub_interrupt(hub, breakpoint_id, cancelled)
            except HubInterruptError as exc:
                raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    @protected.delete("/chats/{chat_id}", status_code=204)
    async def delete_chat(chat_id: str) -> None:
        record = await index.get(chat_id)
        if record is None:
            raise HTTPException(404, "chat not found")
        await _cancel_hub_hitl_for_chat(chat_id, record.session_id)
        with contextlib.suppress(Exception):
            await acp.cancel(record.session_id)
        await index.delete(chat_id)

    @protected.post("/chats/{chat_id}/load")
    async def load_chat(chat_id: str) -> Any:
        record = await record_or_404(chat_id)
        return await acp.load_session(record.session_id)

    @protected.get("/chats/{chat_id}/transcript")
    async def chat_transcript(chat_id: str) -> dict[str, Any]:
        """Cursor-backed transcript snapshot + running startup hint.

        Resyncs session history from Cursor (session/load) so cold clients get the
        full session, not only a cached local mirror.
        """
        record = await record_or_404(chat_id)
        events = await acp.resync_session_history(record.session_id)
        return {
            "chatId": record.chat_id,
            "sessionId": record.session_id,
            "running": acp.prompt_running_for(record.session_id),
            "events": events,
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
        # Hub ACTIVE HITLs keep notifying until resolved — cancel them first so
        # in-flight hub.wait() unblocks and ACP sees cancelled, then kill the turn.
        try:
            await _cancel_hub_hitl_for_chat(chat_id, record.session_id)
        except HTTPException as exc:
            logger.warning(
                "cancel: hub HITL cleanup failed for %s (%s); still cancelling ACP",
                chat_id,
                exc.detail,
            )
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

    @protected.get("/files/paths")
    async def files_paths(query: str = Query("")) -> dict[str, Any]:
        paths = await workspace.paths_matching(query)
        return {
            "paths": paths,
            "entries": [
                {"path": path, "name": path.split("/")[-1], "type": "file"}
                for path in paths
            ],
        }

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

    @protected.get("/plans/content")
    async def read_plan(path: str) -> dict[str, Any]:
        plans_dir = plans_dir_for_workspace(resolved.workspace)
        try:
            return await asyncio.to_thread(read_plan_file, path, plans_dir=plans_dir)
        except PlanFileError as exc:
            raise HTTPException(400, str(exc)) from exc

    @protected.put("/files/content")
    async def write_file(body: FileWrite, path: str | None = None) -> dict[str, Any]:
        target = path or body.path
        if not target:
            raise HTTPException(422, "path is required")
        await workspace.write(target, body.content)
        return {"path": target, "content": body.content, "written": True}

    @protected.delete("/files/content")
    async def delete_file(path: str) -> dict[str, Any]:
        await workspace.delete(path)
        return {"path": path, "deleted": True}

    @protected.post("/files/rename")
    async def rename_file(body: FileRename) -> dict[str, Any]:
        await workspace.rename(body.from_path, body.to_path)
        return {"path": body.to_path, "renamed": True}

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
        return {"items": items}

    @protected.post("/hitl/{interrupt_id}/resolve")
    async def resolve_hitl(
        interrupt_id: str,
        body: ResolveBody,
        mfe_session: str | None = Header(default=None, alias="X-Pantheon-Mfe-Session"),
    ) -> JSONResponse:
        try:
            await resolve_hub_interrupt(hub, interrupt_id, body.answer, mfe_session)
        except HubInterruptError as exc:
            logger.warning("HITL resolve failed for %s: %s", interrupt_id, exc)
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
        logger.info("HITL resolved for %s", interrupt_id)
        return JSONResponse(content=None, status_code=204)

    api.include_router(protected)
    app.include_router(api)
    written = write_openapi_file(app)
    if written is not None:
        logger.info("Wrote OpenAPI schema to %s", written)
    return app
