from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import pytest

import pantheon_cursor.app as app_mod
from pantheon_cursor.app import create_app
from pantheon_cursor.config import Settings


def _patch_setup_ready(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fake: Path) -> None:
    async def ready_setup(*_args, **_kwargs):
        return {
            "runtime": "ready",
            "auth": "ready",
            "detail": "test",
            "seed": "ready",
            "workspaceAgentDir": str(tmp_path / "bin" / "cursor-agent"),
        }

    monkeypatch.setattr(app_mod, "setup_status", ready_setup)
    monkeypatch.setattr(
        app_mod,
        "workspace_cli_argv",
        lambda _ws: (sys.executable, "-u", str(fake)),
    )


def _settings(
    tmp_path: Path,
    fake: Path,
    *,
    port: int,
    hub_url: str | None = None,
    hub_token: str | None = None,
) -> Settings:
    settings = Settings(
        instance_id="instance-1",
        instance_nickname="My Cursor",
        agent_id="agent-1",
        proxy_secret="secret",
        workspace=tmp_path,
        data_dir=tmp_path / "data",
        cursor_argv=(sys.executable, "-u", str(fake)),
        port=port,
        hub_url=hub_url,
        hub_token=hub_token,
    )
    settings.data_dir.mkdir()
    return settings


async def _wait_acp(app, want: str = "ready") -> None:
    for _ in range(200):
        if app.state.acp.status == want:
            return
        await asyncio.sleep(0.01)
    raise AssertionError(f"ACP status={app.state.acp.status!r} detail={app.state.acp.detail!r}")


@pytest.mark.asyncio
async def test_health_auth_and_chat_basics(tmp_path, monkeypatch):
    fake = Path(__file__).with_name("fake_acp.py")
    _patch_setup_ready(monkeypatch, tmp_path, fake)
    app = create_app(_settings(tmp_path, fake, port=8765))
    async with app.router.lifespan_context(app):
        await _wait_acp(app)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            health = await client.get("/api/v1/health")
            assert health.status_code == 200
            body = health.json()
            assert body["status"] == "ready"
            assert body["instanceNickname"] == "My Cursor"
            assert body["acp"]["status"] == "ready"
            assert body["acp"]["promptActive"] is False
            assert "lastStderr" in body["acp"]

            assert (await client.get("/api/v1/chats")).status_code == 401
            headers = {"authorization": "Bearer secret"}
            created = await client.post(
                "/api/v1/chats", headers=headers, json={"title": "Test"}
            )
            assert created.status_code == 201
            chat = created.json()
            loaded = await client.post(
                f"/api/v1/chats/{chat['chatId']}/load",
                headers=headers,
                json={},
            )
            assert loaded.status_code == 200
            state = loaded.json()
            assert state["sessionId"] == chat["sessionId"]
            assert state["modes"]["currentModeId"] == "agent"
            assert len(state["modes"]["availableModes"]) == 3
            prompt = await client.post(
                f"/api/v1/chats/{chat['chatId']}/prompt",
                headers=headers,
                json={"text": "hello"},
            )
            assert prompt.status_code == 202
            assert prompt.json()["accepted"] is True
            await asyncio.sleep(0.05)
            listed = await client.get("/api/v1/chats", headers=headers)
            assert listed.json()[0]["chatId"] == chat["chatId"]
            assert listed.json()[0]["title"] == "Test"
            renamed = await client.patch(
                f"/api/v1/chats/{chat['chatId']}",
                headers=headers,
                json={"title": "Renamed"},
            )
            assert renamed.json()["title"] == "Renamed"
            deleted = await client.delete(
                f"/api/v1/chats/{chat['chatId']}", headers=headers
            )
            assert deleted.status_code == 204

            defaulted = await client.post(
                "/api/v1/chats", headers=headers, json={"title": "New chat"}
            )
            assert defaulted.status_code == 201
            default_chat = defaulted.json()
            prompted = await client.post(
                f"/api/v1/chats/{default_chat['chatId']}/prompt",
                headers=headers,
                json={"text": "What about the README?"},
            )
            assert prompted.status_code == 202
            listed_default = await client.get("/api/v1/chats", headers=headers)
            titled = next(
                item for item in listed_default.json() if item["chatId"] == default_chat["chatId"]
            )
            assert titled["title"] == "What about the README?"
            await client.delete(f"/api/v1/chats/{default_chat['chatId']}", headers=headers)


@pytest.mark.asyncio
async def test_boot_without_setup_is_setup_required(tmp_path):
    settings = Settings(
        instance_id="instance-1",
        instance_nickname="My Cursor",
        agent_id="agent-1",
        proxy_secret="secret",
        workspace=tmp_path,
        data_dir=tmp_path / "data",
        cursor_argv=(),
        port=8764,
        hub_url=None,
        hub_token=None,
    )
    settings.data_dir.mkdir()
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        await _wait_acp(app, want="setup_required")
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            health = await client.get("/api/v1/health")
            assert health.status_code == 200
            body = health.json()
            assert body["acp"]["status"] == "setup_required"
            assert body["acp"]["setup"]["runtime"] == "missing"
            assert body["acp"]["setup"]["auth"] == "needed"


@pytest.mark.asyncio
async def test_transcript_loads_session_history(tmp_path, monkeypatch):
    fake = Path(__file__).with_name("fake_acp.py")
    _patch_setup_ready(monkeypatch, tmp_path, fake)
    app = create_app(_settings(tmp_path, fake, port=8767))
    async with app.router.lifespan_context(app):
        await _wait_acp(app)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            headers = {"authorization": "Bearer secret"}
            created = await client.post(
                "/api/v1/chats", headers=headers, json={"title": "History"}
            )
            assert created.status_code == 201
            chat = created.json()
            assert chat["sessionId"] in app.state.acp._sessions
            transcript = await client.get(
                f"/api/v1/chats/{chat['chatId']}/transcript",
                headers=headers,
            )
            assert transcript.status_code == 200
            events = transcript.json().get("events") or []
            assert any(
                event.get("type") == "message"
                and event.get("role") == "user"
                and "loaded history" in str(event.get("text") or "")
                for event in events
            ), events


@pytest.mark.asyncio
async def test_draft_endpoints_promote_and_discard(tmp_path, monkeypatch):
    fake = Path(__file__).with_name("fake_acp.py")
    _patch_setup_ready(monkeypatch, tmp_path, fake)
    app = create_app(_settings(tmp_path, fake, port=8766))
    async with app.router.lifespan_context(app):
        await _wait_acp(app)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            headers = {"authorization": "Bearer secret"}

            draft = await client.post("/api/v1/drafts", headers=headers)
            assert draft.status_code == 201
            state = draft.json()
            session_id = state["sessionId"]
            assert state["modes"]["currentModeId"] == "agent"
            assert (await client.get("/api/v1/chats", headers=headers)).json() == []

            mode = await client.post(
                f"/api/v1/drafts/{session_id}/mode",
                headers=headers,
                json={"modeId": "ask"},
            )
            assert mode.status_code == 200

            promoted = await client.post(
                f"/api/v1/drafts/{session_id}/promote",
                headers=headers,
                json={"title": "Promoted"},
            )
            assert promoted.status_code == 201
            chat = promoted.json()
            assert chat["sessionId"] == session_id
            listed = (await client.get("/api/v1/chats", headers=headers)).json()
            assert len(listed) == 1
            assert listed[0]["chatId"] == chat["chatId"]

            assert app.state.acp.is_draft(session_id) is False
            gone = await client.post(
                f"/api/v1/drafts/{session_id}/mode",
                headers=headers,
                json={"modeId": "agent"},
            )
            assert gone.status_code == 404

            other = (await client.post("/api/v1/drafts", headers=headers)).json()
            discard = await client.delete(
                f"/api/v1/drafts/{other['sessionId']}", headers=headers
            )
            assert discard.status_code == 204
            assert app.state.acp.is_draft(other["sessionId"]) is False
            assert (await client.get("/api/v1/chats", headers=headers)).json()[0][
                "chatId"
            ] == chat["chatId"]


@pytest.mark.asyncio
async def test_prompt_does_not_auto_clear_hub_hitl(tmp_path, monkeypatch):
    fake = Path(__file__).with_name("fake_acp.py")
    _patch_setup_ready(monkeypatch, tmp_path, fake)
    app = create_app(
        _settings(tmp_path, fake, port=8770, hub_url="http://hub.test", hub_token="tok")
    )
    async with app.router.lifespan_context(app):
        await _wait_acp(app)
        hub = app.state.hub
        hub.active = AsyncMock(return_value=[])  # type: ignore[method-assign]
        hub.resolve = AsyncMock(return_value={"status": "RESOLVED"})  # type: ignore[method-assign]
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            headers = {"authorization": "Bearer secret"}
            created = await client.post(
                "/api/v1/chats", headers=headers, json={"title": "No auto clear"}
            )
            chat = created.json()
            prompt = await client.post(
                f"/api/v1/chats/{chat['chatId']}/prompt",
                headers=headers,
                json={"text": "hello"},
            )
            assert prompt.status_code == 202
            hub.resolve.assert_not_awaited()
            hub.active.assert_not_awaited()


@pytest.mark.asyncio
async def test_cancel_resolves_active_hub_hitl(tmp_path, monkeypatch):
    fake = Path(__file__).with_name("fake_acp.py")
    _patch_setup_ready(monkeypatch, tmp_path, fake)
    app = create_app(
        _settings(tmp_path, fake, port=8775, hub_url="http://hub.test", hub_token="tok")
    )
    async with app.router.lifespan_context(app):
        await _wait_acp(app)
        hub = app.state.hub
        hub.active = AsyncMock(
            return_value=[
                {
                    "breakpointId": "cursor_stopme",
                    "payloadContext": {"chatId": "will-replace", "sessionId": "will-replace"},
                }
            ]
        )  # type: ignore[method-assign]
        hub.resolve = AsyncMock(return_value={"status": "RESOLVED"})  # type: ignore[method-assign]
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            headers = {"authorization": "Bearer secret"}
            created = await client.post(
                "/api/v1/chats", headers=headers, json={"title": "Stop hard"}
            )
            chat = created.json()
            chat_id = chat["chatId"]
            session_id = chat["sessionId"]
            hub.active = AsyncMock(
                return_value=[
                    {
                        "breakpointId": "cursor_stopme",
                        "payloadContext": {"chatId": chat_id, "sessionId": session_id},
                    }
                ]
            )  # type: ignore[method-assign]
            cancelled = await client.post(f"/api/v1/chats/{chat_id}/cancel", headers=headers)
            assert cancelled.status_code == 202
            hub.active.assert_awaited()
            hub.resolve.assert_awaited_once()
            assert hub.resolve.await_args.args[0] == "cursor_stopme"
            assert hub.resolve.await_args.args[1] == {"outcome": {"outcome": "cancelled"}}
