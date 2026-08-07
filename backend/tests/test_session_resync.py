from __future__ import annotations

import sys
from pathlib import Path

import pytest

from pantheon_cursor.acp.process import AcpClient
from pantheon_cursor.acp.rpc import RpcError


@pytest.mark.asyncio
async def test_resync_session_history_pulls_cursor_while_cached(tmp_path: Path) -> None:
    fake = Path(__file__).with_name("fake_acp.py")

    async def hitl(_method, _params):
        return {"outcome": {"outcome": "cancelled"}}

    client = AcpClient((sys.executable, "-u", str(fake)), tmp_path, hitl)
    await client.start()
    try:
        created = await client.new_session()
        session_id = created["sessionId"]
        # Cache hit path for load_session must not be enough for cold transcript.
        assert (await client.load_session(session_id))["sessionId"] == session_id
        await client.prompt(session_id, "latest user turn")

        events = await client.resync_session_history(session_id)
        texts = [
            event.get("text")
            for event in events
            if event.get("type") == "message" and event.get("text")
        ]
        assert "latest user turn" in texts
        assert "ok" in texts
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_create_plan_injects_active_session_id(tmp_path: Path) -> None:
    seen: dict[str, object] = {}

    async def hitl(method, params):
        seen["method"] = method
        seen["params"] = params
        return {"outcome": {"outcome": "cancelled"}}

    client = AcpClient((sys.executable, "-u", "unused"), tmp_path, hitl)
    client._active_prompt_session_id = "session-active"
    result = await client._on_request("cursor/create_plan", {"name": "Ship it", "overview": "Do work"})
    assert result["outcome"]["outcome"] == "cancelled"
    assert seen["method"] == "cursor/create_plan"
    assert seen["params"]["sessionId"] == "session-active"


@pytest.mark.asyncio
async def test_notification_stamps_active_session_id(tmp_path: Path) -> None:
    async def hitl(_method, _params):
        return {"outcome": {"outcome": "cancelled"}}

    client = AcpClient((sys.executable, "-u", "unused"), tmp_path, hitl)
    client._active_prompt_session_id = "session-active"
    await client._on_notification(
        "session/update",
        {
            "update": {
                "sessionUpdate": "agent_message_chunk",
                "content": {"type": "text", "text": "from cursor"},
            }
        },
    )
    events = client.retained_transcript("session-active")
    assert any(
        event.get("type") == "message"
        and event.get("role") == "assistant"
        and event.get("text") == "from cursor"
        and event.get("sessionId") == "session-active"
        for event in events
    )


@pytest.mark.asyncio
async def test_resync_keeps_retained_when_load_rejected(tmp_path: Path) -> None:
    async def hitl(_method, _params):
        return {"outcome": {"outcome": "cancelled"}}

    class RejectingRpc:
        async def request(self, method: str, params=None):
            raise RpcError("session already loaded")

    client = AcpClient((sys.executable, "-u", "unused"), tmp_path, hitl)
    client._entry("s1")
    client._events.append(
        {"type": "message", "role": "user", "text": "live", "sessionId": "s1"}
    )
    client.rpc = RejectingRpc()  # type: ignore[assignment]
    client.status = "ready"

    events = await client.resync_session_history("s1")
    assert events[0]["text"] == "live"


@pytest.mark.asyncio
async def test_resync_keeps_longer_retained_when_load_is_sparse(tmp_path: Path) -> None:
    async def hitl(_method, _params):
        return {"outcome": {"outcome": "cancelled"}}

    client = AcpClient((sys.executable, "-u", "unused"), tmp_path, hitl)
    client._entry("s1")
    for text, role in (
        ("first", "user"),
        ("one", "assistant"),
        ("second", "user"),
        ("two", "assistant"),
        ("third", "user"),
        ("three", "assistant"),
    ):
        client._events.append(
            {"type": "message", "role": role, "text": text, "sessionId": "s1"}
        )

    class SparseLoadRpc:
        async def request(self, method: str, params=None):
            assert method == "session/load"
            # Cursor emits only the first turn during load — must not wipe middle.
            await client._on_notification(
                "session/update",
                {
                    "sessionId": "s1",
                    "update": {
                        "sessionUpdate": "user_message_chunk",
                        "content": {"type": "text", "text": "first"},
                    },
                },
            )
            await client._on_notification(
                "session/update",
                {
                    "sessionId": "s1",
                    "update": {
                        "sessionUpdate": "agent_message_chunk",
                        "content": {"type": "text", "text": "one"},
                    },
                },
            )
            return {}

    client.rpc = SparseLoadRpc()  # type: ignore[assignment]
    client.status = "ready"

    events = await client.resync_session_history("s1")
    texts = [
        event.get("text")
        for event in events
        if event.get("type") == "message" and event.get("text")
    ]
    assert "first" in texts
    assert "second" in texts
    assert "third" in texts
    assert "two" in texts
    assert "three" in texts
