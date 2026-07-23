from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import httpx
import pytest

from pantheon_cursor.app import create_app
from pantheon_cursor.config import Settings


@pytest.mark.asyncio
async def test_health_auth_and_chat_basics(tmp_path):
    fake = Path(__file__).with_name("fake_acp.py")
    settings = Settings(
        instance_id="instance-1",
        instance_nickname="My Cursor",
        agent_id="agent-1",
        proxy_secret="secret",
        workspace=tmp_path,
        data_dir=tmp_path / "data",
        cursor_argv=(sys.executable, "-u", str(fake)),
        port=8765,
        hub_url=None,
        hub_token=None,
    )
    settings.data_dir.mkdir()
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        for _ in range(100):
            if app.state.acp.status != "starting":
                break
            await asyncio.sleep(0.01)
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
            # Explicit titles are left alone on prompt.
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
            titled = next(item for item in listed_default.json() if item["chatId"] == default_chat["chatId"])
            assert titled["title"] == "What about the README?"
            await client.delete(f"/api/v1/chats/{default_chat['chatId']}", headers=headers)


@pytest.mark.asyncio
async def test_draft_endpoints_promote_and_discard(tmp_path):
    fake = Path(__file__).with_name("fake_acp.py")
    settings = Settings(
        instance_id="instance-1",
        instance_nickname="My Cursor",
        agent_id="agent-1",
        proxy_secret="secret",
        workspace=tmp_path,
        data_dir=tmp_path / "data",
        cursor_argv=(sys.executable, "-u", str(fake)),
        port=8766,
        hub_url=None,
        hub_token=None,
    )
    settings.data_dir.mkdir()
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        for _ in range(100):
            if app.state.acp.status != "starting":
                break
            await asyncio.sleep(0.01)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            headers = {"authorization": "Bearer secret"}

            # A draft is a real session with modes but no chat-list entry.
            draft = await client.post("/api/v1/drafts", headers=headers)
            assert draft.status_code == 201
            state = draft.json()
            session_id = state["sessionId"]
            assert state["modes"]["currentModeId"] == "agent"
            assert (await client.get("/api/v1/chats", headers=headers)).json() == []

            # Draft config/mode apply while it is a draft.
            mode = await client.post(
                f"/api/v1/drafts/{session_id}/mode",
                headers=headers,
                json={"modeId": "ask"},
            )
            assert mode.status_code == 200

            # Promotion creates exactly one chat bound to the same session.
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

            # Once promoted it is no longer a draft, so draft routes 404.
            assert app.state.acp.is_draft(session_id) is False
            gone = await client.post(
                f"/api/v1/drafts/{session_id}/mode",
                headers=headers,
                json={"modeId": "agent"},
            )
            assert gone.status_code == 404

            # A separate draft can be discarded and then 404s.
            other = (await client.post("/api/v1/drafts", headers=headers)).json()
            discard = await client.delete(
                f"/api/v1/drafts/{other['sessionId']}", headers=headers
            )
            assert discard.status_code == 204
            assert app.state.acp.is_draft(other["sessionId"]) is False
            assert (await client.get("/api/v1/chats", headers=headers)).json()[0][
                "chatId"
            ] == chat["chatId"]
