from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from .acp_debug import acp_debug
from .hub import HubClient, HubError

EmitHitl = Callable[..., Awaitable[None]]

_CANCELLED = {"outcome": {"outcome": "cancelled"}}


class HubInterruptError(RuntimeError):
    """Hub HITL raise/wait/resolve failed; no local bridge."""

    def __init__(self, message: str, *, status_code: int = 502):
        self.status_code = status_code
        super().__init__(message)


async def create_hub_interrupt(
    hub: HubClient,
    *,
    breakpoint_id: str,
    headline: str,
    summary: str,
    payload: dict[str, Any],
) -> None:
    """Create interrupt on Hub. Raises HubInterruptError if Hub is unavailable."""
    if not hub.base_url:
        raise HubInterruptError("HITL hub is not configured", status_code=502)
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
        raise HubInterruptError(str(exc), status_code=502) from exc


async def raise_hub_interrupt(
    hub: HubClient,
    *,
    method: str,
    headline: str,
    summary: str,
    payload: dict[str, Any],
    session_id: str | None = None,
    chat_id: str | None = None,
    emit_hitl: EmitHitl | None = None,
    emit_params: dict[str, Any] | None = None,
    source: str | None = None,
) -> Any:
    """Create Hub interrupt, optional SSE hint, await Hub resolution only."""
    breakpoint_id = f"cursor_{uuid.uuid4().hex}"
    await create_hub_interrupt(
        hub,
        breakpoint_id=breakpoint_id,
        headline=headline,
        summary=summary,
        payload=payload,
    )
    debug_fields: dict[str, Any] = {
        "method": method,
        "breakpointId": breakpoint_id,
        "sessionId": session_id,
        "chatId": chat_id,
        "hub": "yes",
    }
    if source:
        debug_fields["source"] = source
    acp_debug("acp.hitl_register", **debug_fields)
    if session_id and emit_hitl is not None:
        await emit_hitl(
            session_id,
            breakpoint_id,
            method,
            emit_params if emit_params is not None else payload,
            title=headline,
            message=summary,
        )
    try:
        return await hub.wait(breakpoint_id)
    except HubError as exc:
        # Interrupt exists on Hub — must go terminal before ACP sees failure.
        try:
            await hub.resolve(breakpoint_id, _CANCELLED)
        except HubError as cleanup_exc:
            message = str(cleanup_exc)
            if "404" not in message and "NOT_FOUND" not in message.upper():
                raise HubInterruptError(
                    f"hub wait failed ({exc}); cleanup resolve failed ({cleanup_exc})",
                    status_code=502,
                ) from cleanup_exc
        raise HubInterruptError(str(exc), status_code=502) from exc


async def resolve_hub_interrupt(
    hub: HubClient,
    breakpoint_id: str,
    resolution: Any,
    mfe_session: str | None = None,
) -> None:
    """Commit HITL on Hub only."""
    if not hub.base_url:
        raise HubInterruptError("HITL hub is not configured", status_code=502)
    try:
        await hub.resolve(breakpoint_id, resolution, mfe_session)
    except HubError as exc:
        message = str(exc)
        status = 404 if "404" in message or "NOT_FOUND" in message.upper() else 502
        raise HubInterruptError(message, status_code=status) from exc


def hub_items_for_chat(
    items: list[dict[str, Any]],
    chat_id: str,
    session_id: str | None = None,
) -> list[dict[str, Any]]:
    """Filter Hub active rows belonging to a chat/session."""
    matches: list[dict[str, Any]] = []
    for item in items:
        payload = item.get("payloadContext") or item.get("payload") or {}
        if not isinstance(payload, dict):
            payload = {}
        item_chat = item.get("chatId") or payload.get("chatId")
        item_session = item.get("sessionId") or payload.get("sessionId")
        if item_chat is not None and str(item_chat) == chat_id:
            matches.append(item)
            continue
        if session_id and item_session is not None and str(item_session) == session_id:
            matches.append(item)
    return matches
