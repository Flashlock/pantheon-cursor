import asyncio
from pathlib import Path

import pytest

from pantheon_cursor.app import (
    SSE_PING_INTERVAL,
    _stream_subscribe_with_ping,
    is_terminal_event,
    sse_ping_frame,
)
from pantheon_cursor.acp.process import AcpClient


def test_sse_ping_frame_is_data_heartbeat() -> None:
    assert sse_ping_frame() == 'data: {"type":"ping"}\n\n'


def test_is_terminal_event() -> None:
    assert is_terminal_event({"type": "stop"})
    assert is_terminal_event({"type": "error"})
    assert not is_terminal_event({"type": "hitl"})
    assert not is_terminal_event({"type": "ping"})
    assert not is_terminal_event({"type": "message"})


def test_retained_transcript_and_running_hint() -> None:
    async def hitl(_method: str, _params: dict) -> dict:
        return {}

    acp = AcpClient(argv=("cursor-agent",), workspace=Path("."), hitl_handler=hitl)
    acp._events.append({"type": "message", "sessionId": "s1", "text": "a"})
    acp._events.append({"type": "message", "sessionId": "s2", "text": "b"})
    acp._events.append({"type": "thought", "sessionId": "s1", "text": "t"})
    assert [e["text"] for e in acp.retained_transcript("s1")] == ["a", "t"]
    assert acp.prompt_running_for("s1") is False
    acp._active_prompt_session_id = "s1"
    assert acp.prompt_running_for("s1") is True
    assert acp.prompt_running_for("s2") is False


def test_keepalive_then_delivers_event(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pantheon_cursor.app.SSE_PING_INTERVAL", 0.05)

    async def subscribe():
        yield {"type": "stream_ready", "sessionId": "s"}
        yield {"type": "message", "sessionId": "s", "text": "first"}
        await asyncio.sleep(0.12)
        yield {"type": "message", "sessionId": "s", "text": "second"}
        yield {"type": "stop", "sessionId": "s", "reason": "end"}

    async def collect() -> list[str]:
        frames: list[str] = []
        async for frame in _stream_subscribe_with_ping(subscribe(), end_on_terminal=True):
            frames.append(frame)
        return frames

    frames = asyncio.run(collect())
    assert any('"type":"ping"' in frame for frame in frames)
    assert any('"text":"first"' in frame for frame in frames)
    assert any('"text":"second"' in frame for frame in frames)
    assert frames[-1].startswith('data: {"type":"stop"')
    assert sum(1 for frame in frames if '"type":"stop"' in frame) == 1


def test_terminal_closes_stream_with_eof() -> None:
    async def subscribe():
        yield {"type": "stream_ready", "sessionId": "s"}
        yield {"type": "message", "sessionId": "s", "text": "hi"}
        yield {"type": "stop", "sessionId": "s", "reason": "end"}
        yield {"type": "message", "sessionId": "s", "text": "should-not-emit"}

    async def collect() -> list[str]:
        frames: list[str] = []
        async for frame in _stream_subscribe_with_ping(subscribe(), end_on_terminal=True):
            frames.append(frame)
        return frames

    frames = asyncio.run(collect())
    assert len(frames) == 3
    assert '"type":"stream_ready"' in frames[0]
    assert '"type":"message"' in frames[1]
    assert '"type":"stop"' in frames[2]


def test_historical_terminal_does_not_end_before_stream_ready() -> None:
    """Prior turn stop/error in replay must not close the SSE body."""

    async def subscribe():
        yield {"type": "message", "sessionId": "s", "text": "old"}
        yield {"type": "stop", "sessionId": "s", "reason": "end"}
        yield {"type": "stream_ready", "sessionId": "s"}
        yield {"type": "message", "sessionId": "s", "text": "live"}
        yield {"type": "stop", "sessionId": "s", "reason": "end"}
        yield {"type": "message", "sessionId": "s", "text": "should-not-emit"}

    async def collect() -> list[str]:
        frames: list[str] = []
        async for frame in _stream_subscribe_with_ping(subscribe(), end_on_terminal=True):
            frames.append(frame)
        return frames

    frames = asyncio.run(collect())
    assert sum(1 for frame in frames if '"type":"stop"' in frame) == 2
    assert any('"text":"live"' in frame for frame in frames)
    assert not any('"text":"should-not-emit"' in frame for frame in frames)
    assert frames[-1].startswith('data: {"type":"stop"')


def test_default_ping_interval() -> None:
    assert SSE_PING_INTERVAL == 15.0
