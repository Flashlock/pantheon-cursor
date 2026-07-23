from __future__ import annotations

import asyncio

import pytest

from pantheon_cursor.hitl_registry import HitlRegistry


@pytest.mark.asyncio
async def test_pending_returns_registered_metadata_until_resolved() -> None:
    registry = HitlRegistry()
    metadata = {
        "breakpointId": "cursor_test",
        "id": "cursor_test",
        "kind": "permission",
        "title": "Approve",
        "message": "Allow tool",
        "payload": {"method": "session/request_permission"},
    }
    future = registry.register("cursor_test", metadata)
    assert registry.pending() == [metadata]

    registry.resolve("cursor_test", {"optionId": "allow"})
    await future
    assert registry.pending() == []


@pytest.mark.asyncio
async def test_discard_removes_pending_metadata() -> None:
    registry = HitlRegistry()
    registry.register(
        "cursor_discard",
        {
            "breakpointId": "cursor_discard",
            "id": "cursor_discard",
            "kind": "question",
            "title": "Question",
            "message": "Answer me",
            "payload": {},
        },
    )
    assert len(registry.pending()) == 1
    registry.discard("cursor_discard")
    assert registry.pending() == []


@pytest.mark.asyncio
async def test_pending_for_chat_filters_by_chat_or_session() -> None:
    registry = HitlRegistry()
    registry.register(
        "bp_chat",
        {
            "breakpointId": "bp_chat",
            "chatId": "chat-1",
            "sessionId": "session-1",
            "kind": "permission",
        },
    )
    registry.register(
        "bp_session",
        {
            "breakpointId": "bp_session",
            "sessionId": "session-1",
            "kind": "question",
        },
    )
    registry.register(
        "bp_other",
        {
            "breakpointId": "bp_other",
            "chatId": "chat-2",
            "sessionId": "session-2",
            "kind": "permission",
        },
    )
    matched = registry.pending_for_chat("chat-1", "session-1")
    assert {item["breakpointId"] for item in matched} == {"bp_chat", "bp_session"}
    assert registry.pending_for_chat("chat-2") == [
        {
            "breakpointId": "bp_other",
            "chatId": "chat-2",
            "sessionId": "session-2",
            "kind": "permission",
        }
    ]

    cancelled = {"outcome": {"outcome": "cancelled"}}
    for item in registry.pending_for_chat("chat-1", "session-1"):
        assert registry.resolve(str(item["breakpointId"]), cancelled)
    assert registry.pending_for_chat("chat-1", "session-1") == []
    assert len(registry.pending()) == 1
    assert registry.pending()[0]["breakpointId"] == "bp_other"
