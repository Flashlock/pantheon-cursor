from __future__ import annotations

import json

import pytest

from pantheon_cursor.session_index import (
    CorruptSessionIndex,
    SessionIndex,
    SessionRecord,
)


@pytest.mark.asyncio
async def test_index_round_trip_uses_atomic_replace(tmp_path):
    index = SessionIndex(tmp_path)
    await index.load()
    record = SessionRecord("session-1", "chat-1", "Title", 0, "/work", "now")
    await index.put(record)

    loaded = SessionIndex(tmp_path)
    await loaded.load()
    assert (await loaded.get("chat-1")) == record
    assert not list(tmp_path.glob("*.tmp-*"))
    assert json.loads((tmp_path / "cursor-sessions.json").read_text())["version"] == 1


@pytest.mark.asyncio
async def test_index_lists_most_recently_updated_first(tmp_path):
    index = SessionIndex(tmp_path)
    await index.load()
    await index.put(SessionRecord("session-older", "chat-older", "Older", 0, "/work", "2026-01-01T00:00:00+00:00"))
    await index.put(SessionRecord("session-newer", "chat-newer", "Newer", 1, "/work", "2026-01-02T00:00:00+00:00"))

    assert [record.chat_id for record in await index.list()] == ["chat-newer", "chat-older"]


@pytest.mark.asyncio
async def test_corrupt_index_fails_fast(tmp_path):
    (tmp_path / "cursor-sessions.json").write_text("{broken", encoding="utf-8")
    with pytest.raises(CorruptSessionIndex, match="corrupt"):
        await SessionIndex(tmp_path).load()


@pytest.mark.asyncio
async def test_get_by_session(tmp_path):
    index = SessionIndex(tmp_path)
    await index.load()
    record = SessionRecord("session-1", "chat-1", "Title", 0, "/work", "now")
    await index.put(record)
    assert await index.get_by_session("session-1") == record
    assert await index.get_by_session("missing") is None
