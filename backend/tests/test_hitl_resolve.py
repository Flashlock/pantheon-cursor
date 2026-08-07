from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

from pantheon_cursor.hitl_resolve import (
    HubInterruptError,
    hub_items_for_chat,
    raise_hub_interrupt,
    resolve_hub_interrupt,
)
from pantheon_cursor.hub import HubClient, HubError
from pantheon_cursor.operator_question import (
    OperatorQuestionError,
    format_ask_question_acp_outcome,
    format_ask_question_mcp_result,
    raise_operator_question,
)


@pytest.mark.asyncio
async def test_raise_hub_interrupt_waits_on_hub_only() -> None:
    hub = HubClient("http://hub.test", "token", "instance-1")
    hub.create_interrupt = AsyncMock(return_value={})  # type: ignore[method-assign]
    hub.wait = AsyncMock(  # type: ignore[method-assign]
        return_value={"outcome": {"outcome": "skipped", "reason": "Skipped by operator"}}
    )
    emitted: list[str] = []

    async def emit_hitl(
        session_id: str,
        breakpoint_id: str,
        method: str,
        params: dict[str, Any],
        *,
        title: str | None = None,
        message: str | None = None,
    ) -> None:
        emitted.append(breakpoint_id)

    resolution = await raise_hub_interrupt(
        hub,
        method="cursor/ask_question",
        headline="Q",
        summary="pick",
        payload={"method": "cursor/ask_question", "questions": []},
        session_id="sess-1",
        chat_id="chat-1",
        emit_hitl=emit_hitl,
    )
    assert resolution["outcome"]["outcome"] == "skipped"
    hub.create_interrupt.assert_awaited_once()
    hub.wait.assert_awaited_once()
    assert emitted and emitted[0].startswith("cursor_")
    assert hub.wait.await_args.args[0] == emitted[0]


@pytest.mark.asyncio
async def test_raise_hub_interrupt_fails_hard_without_hub() -> None:
    hub = HubClient(None, None, "instance-1")
    with pytest.raises(HubInterruptError):
        await raise_hub_interrupt(
            hub,
            method="session/request_permission",
            headline="Permission",
            summary="Shell",
            payload={"method": "session/request_permission"},
        )


@pytest.mark.asyncio
async def test_resolve_hub_interrupt_calls_hub_only() -> None:
    hub = HubClient("http://hub.test", "token", "instance-1")
    hub.resolve = AsyncMock(return_value={"status": "RESOLVED"})  # type: ignore[method-assign]
    await resolve_hub_interrupt(
        hub,
        "bp1",
        {"outcome": {"outcome": "skipped", "reason": "Skipped by operator"}},
    )
    hub.resolve.assert_awaited_once()


@pytest.mark.asyncio
async def test_resolve_hub_interrupt_maps_not_found() -> None:
    hub = HubClient("http://hub.test", "token", "instance-1")
    hub.resolve = AsyncMock(side_effect=HubError("hub resolve failed (404)"))  # type: ignore[method-assign]
    with pytest.raises(HubInterruptError) as exc_info:
        await resolve_hub_interrupt(hub, "missing", {"outcome": {"outcome": "cancelled"}})
    assert exc_info.value.status_code == 404


def test_hub_items_for_chat_filters() -> None:
    items = [
        {"breakpointId": "a", "payloadContext": {"chatId": "c1", "sessionId": "s1"}},
        {"breakpointId": "b", "payloadContext": {"chatId": "c2", "sessionId": "s2"}},
        {"breakpointId": "c", "payloadContext": {"sessionId": "s1"}},
    ]
    matched = hub_items_for_chat(items, "c1", "s1")
    assert {item["breakpointId"] for item in matched} == {"a", "c"}


@pytest.mark.asyncio
async def test_raise_operator_question_hub_only() -> None:
    hub = HubClient("http://hub.test", "token", "instance-1")
    hub.create_interrupt = AsyncMock(return_value={})  # type: ignore[method-assign]
    hub.wait = AsyncMock(return_value={"answers": {"scope": ["a"]}})  # type: ignore[method-assign]
    resolution = await raise_operator_question(
        session_id="sess-1",
        chat_id="chat-1",
        title="Scope",
        questions=[
            {
                "id": "scope",
                "prompt": "Which scope?",
                "options": [{"id": "a", "label": "A"}],
            }
        ],
        hub=hub,
        emit_hitl=None,
    )
    assert resolution == {"answers": {"scope": ["a"]}}
    hub.create_interrupt.assert_awaited_once()
    hub.wait.assert_awaited_once()


@pytest.mark.asyncio
async def test_raise_operator_question_no_hub_fails() -> None:
    hub = HubClient(None, None, "instance-1")
    with pytest.raises(OperatorQuestionError):
        await raise_operator_question(
            session_id="sess-1",
            chat_id=None,
            title=None,
            questions=[
                {
                    "id": "scope",
                    "prompt": "Which scope?",
                    "options": [{"id": "a", "label": "A"}],
                }
            ],
            hub=hub,
            emit_hitl=None,
        )


def test_format_skipped_outcome_passthrough() -> None:
    skipped = {"outcome": {"outcome": "skipped", "reason": "Skipped by operator"}}
    assert format_ask_question_acp_outcome(skipped) == skipped
    mcp = format_ask_question_mcp_result(skipped)
    assert '"skipped"' in mcp["content"][0]["text"]


def test_format_answered_outcome() -> None:
    result = format_ask_question_acp_outcome({"answers": {"scope": ["a"]}})
    assert result["outcome"]["outcome"] == "answered"


@pytest.mark.asyncio
async def test_raise_hub_interrupt_wait_failure_cancels_on_hub() -> None:
    hub = HubClient("http://hub.test", "token", "instance-1")
    hub.create_interrupt = AsyncMock(return_value={})  # type: ignore[method-assign]
    hub.wait = AsyncMock(side_effect=HubError("hub poll failed (502)"))  # type: ignore[method-assign]
    hub.resolve = AsyncMock(return_value={"status": "RESOLVED"})  # type: ignore[method-assign]
    with pytest.raises(HubInterruptError, match="hub poll failed"):
        await raise_hub_interrupt(
            hub,
            method="cursor/ask_question",
            headline="Q",
            summary="pick",
            payload={"method": "cursor/ask_question"},
            session_id="sess-1",
            chat_id="chat-1",
        )
    hub.resolve.assert_awaited_once()
    assert hub.resolve.await_args.args[1] == {"outcome": {"outcome": "cancelled"}}
    assert hub.resolve.await_args.args[0] == hub.wait.await_args.args[0]


@pytest.mark.asyncio
async def test_raise_hub_interrupt_wait_failure_cleanup_404_ok() -> None:
    hub = HubClient("http://hub.test", "token", "instance-1")
    hub.create_interrupt = AsyncMock(return_value={})  # type: ignore[method-assign]
    hub.wait = AsyncMock(side_effect=HubError("HITL request was aborted"))  # type: ignore[method-assign]
    hub.resolve = AsyncMock(side_effect=HubError("hub resolve failed (404)"))  # type: ignore[method-assign]
    with pytest.raises(HubInterruptError, match="aborted"):
        await raise_hub_interrupt(
            hub,
            method="session/request_permission",
            headline="Permission",
            summary="Shell",
            payload={"method": "session/request_permission"},
        )
    hub.resolve.assert_awaited_once()
