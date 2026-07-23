from __future__ import annotations

import sys
from pathlib import Path

import pytest

from pantheon_cursor.acp.process import AcpClient


@pytest.mark.asyncio
async def test_session_list_and_live_session_cache(tmp_path: Path) -> None:
    fake = Path(__file__).with_name("fake_acp.py")

    async def hitl(_method, _params):
        return {"outcome": {"outcome": "cancelled"}}

    client = AcpClient(
        (sys.executable, "-u", str(fake)),
        tmp_path,
        hitl,
        [{"name": "pantheon", "type": "http", "url": "http://127.0.0.1/mcp"}],
    )
    await client.start()
    try:
        assert client.status == "ready"
        assert await client.list_sessions() == []
        created = await client.new_session()
        loaded = await client.load_session(created["sessionId"])
        assert loaded == created
        await client.prompt(created["sessionId"], "hello")
        subscription = client.subscribe(created["sessionId"])
        try:
            assert (await anext(subscription))["type"] == "message"
            assert (await anext(subscription))["type"] == "stop"
            ready = await anext(subscription)
            assert ready == {"type": "stream_ready", "sessionId": created["sessionId"]}
        finally:
            await subscription.aclose()
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_draft_session_lifecycle(tmp_path: Path) -> None:
    fake = Path(__file__).with_name("fake_acp.py")

    async def hitl(_method, _params):
        return {"outcome": {"outcome": "cancelled"}}

    client = AcpClient((sys.executable, "-u", str(fake)), tmp_path, hitl)
    await client.start()
    try:
        draft = await client.new_draft_session()
        session_id = draft["sessionId"]
        assert client.is_draft(session_id) is True
        # A draft's state is still loadable (modes/config available up front).
        assert (await client.load_session(session_id))["sessionId"] == session_id

        # Promotion flips it to persisted without dropping the session state.
        assert client.promote_draft(session_id) is True
        assert client.is_draft(session_id) is False
        assert client.promote_draft(session_id) is False
        assert (await client.load_session(session_id))["sessionId"] == session_id

        # A second draft can be discarded outright.
        other = (await client.new_draft_session())["sessionId"]
        assert client.is_draft(other) is True
        client.discard_session(other)
        assert client.is_draft(other) is False
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_subscribe_skips_live_copies_of_replayed_events(tmp_path: Path) -> None:
    async def hitl(_method, _params):
        return {"outcome": {"outcome": "cancelled"}}

    client = AcpClient((sys.executable, "-u", "unused"), tmp_path, hitl)
    event = {"type": "message", "role": "assistant", "text": "hi", "sessionId": "s1"}
    client._events.append(event)

    subscription = client.subscribe("s1")
    try:
        assert (await anext(subscription)) is event
        for queue in client._subscribers:
            queue.put_nowait(event)
        assert (await anext(subscription)) == {"type": "stream_ready", "sessionId": "s1"}
        live = {"type": "message", "role": "assistant", "text": "world", "sessionId": "s1"}
        for queue in client._subscribers:
            queue.put_nowait(live)
        assert (await anext(subscription)) is live
    finally:
        await subscription.aclose()


@pytest.mark.asyncio
async def test_sweep_and_close_drop_only_drafts(tmp_path: Path) -> None:
    fake = Path(__file__).with_name("fake_acp.py")

    async def hitl(_method, _params):
        return {"outcome": {"outcome": "cancelled"}}

    client = AcpClient((sys.executable, "-u", str(fake)), tmp_path, hitl)
    await client.start()
    try:
        persisted = (await client.new_session())["sessionId"]
        aged = (await client.new_draft_session())["sessionId"]
        fresh = (await client.new_draft_session())["sessionId"]
        # Backdate the aged draft so it is past the max age.
        client._sessions[aged].created_at -= 10_000

        swept = client.sweep_drafts(max_age_seconds=60.0)
        assert swept == 1
        assert client.is_draft(aged) is False
        assert client.is_draft(fresh) is True
        # Persisted sessions are never swept.
        assert persisted in client._sessions
    finally:
        await client.close()
    # close() drops remaining drafts but keeps nothing leaking.
    assert not any(entry.draft for entry in client._sessions.values())
