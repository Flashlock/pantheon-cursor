from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient

from pantheon_cursor.app import create_app
from pantheon_cursor.config import Settings


def _settings(tmp_path: Path, port: int) -> Settings:
    fake = Path(__file__).with_name("fake_acp.py")
    settings = Settings(
        instance_id="instance-1",
        instance_nickname="My Cursor",
        agent_id="agent-1",
        proxy_secret="secret",
        workspace=tmp_path,
        data_dir=tmp_path / "data",
        cursor_argv=(sys.executable, "-u", str(fake)),
        port=port,
        hub_url=None,
        hub_token=None,
    )
    settings.data_dir.mkdir()
    return settings


async def _ready(app) -> None:
    for _ in range(200):
        if app.state.acp.status == "ready":
            return
        await asyncio.sleep(0.01)
    raise AssertionError(f"ACP status={app.state.acp.status!r} detail={app.state.acp.detail!r}")


def _auth(app) -> dict[str, str]:
    # NotifyMcp token lives on the router instance created in create_app;
    # recover it from the MCP server config stamped into AcpClient.
    mcp_servers = app.state.acp.mcp_servers
    assert mcp_servers
    headers = mcp_servers[0]["headers"]
    token = next(h["value"].removeprefix("Bearer ") for h in headers if h["name"] == "Authorization")
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_mcp_tools_list_includes_ask_and_notify(tmp_path: Path, patch_setup_ready) -> None:
    fake = Path(__file__).with_name("fake_acp.py")
    patch_setup_ready(tmp_path, fake)
    app = create_app(_settings(tmp_path, 8781))
    async with app.router.lifespan_context(app):
        await _ready(app)
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/mcp",
                headers=_auth(app),
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            )
    assert response.status_code == 200
    body = response.json()
    names = {tool["name"] for tool in body["result"]["tools"]}
    assert names == {"pantheon_notify", "pantheon_ask_question"}


@pytest.mark.asyncio
async def test_mcp_initialize_server_name_pantheon(tmp_path: Path, patch_setup_ready) -> None:
    fake = Path(__file__).with_name("fake_acp.py")
    patch_setup_ready(tmp_path, fake)
    app = create_app(_settings(tmp_path, 8782))
    async with app.router.lifespan_context(app):
        await _ready(app)
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/mcp",
                headers=_auth(app),
                json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            )
    assert response.json()["result"]["serverInfo"]["name"] == "pantheon"


@pytest.mark.asyncio
async def test_mcp_ask_question_no_active_session(tmp_path: Path, patch_setup_ready) -> None:
    fake = Path(__file__).with_name("fake_acp.py")
    patch_setup_ready(tmp_path, fake)
    app = create_app(_settings(tmp_path, 8783))
    async with app.router.lifespan_context(app):
        await _ready(app)
        app.state.acp._active_prompt_session_id = None
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/mcp",
                headers=_auth(app),
                json={
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {
                        "name": "pantheon_ask_question",
                        "arguments": {
                            "questions": [
                                {
                                    "id": "scope",
                                    "prompt": "Which?",
                                    "options": [{"id": "a", "label": "A"}],
                                }
                            ]
                        },
                    },
                },
            )
    body = response.json()
    assert body["error"]["message"] == "no_active_session"


@pytest.mark.asyncio
async def test_mcp_ask_question_invalid_args(tmp_path: Path, patch_setup_ready) -> None:
    fake = Path(__file__).with_name("fake_acp.py")
    patch_setup_ready(tmp_path, fake)
    app = create_app(_settings(tmp_path, 8784))
    async with app.router.lifespan_context(app):
        await _ready(app)
        app.state.acp._active_prompt_session_id = "sess-1"
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/mcp",
                headers=_auth(app),
                json={
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "pantheon_ask_question",
                        "arguments": {"questions": []},
                    },
                },
            )
    assert response.json()["error"]["code"] == -32602


def _mock_hub_resolve(app, resolution: dict) -> None:
    app.state.hub.base_url = "http://hub.test"
    app.state.hub.create_interrupt = AsyncMock(return_value={})
    app.state.hub.wait = AsyncMock(return_value=resolution)


@pytest.mark.asyncio
async def test_mcp_ask_question_call_resolve(tmp_path: Path, patch_setup_ready) -> None:
    fake = Path(__file__).with_name("fake_acp.py")
    patch_setup_ready(tmp_path, fake)
    app = create_app(_settings(tmp_path, 8785))
    async with app.router.lifespan_context(app):
        await _ready(app)
        app.state.acp._active_prompt_session_id = "sess-ask"
        _mock_hub_resolve(app, {"answers": {"scope": ["b"]}})
        transport = ASGITransport(app=app)

        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/mcp",
                headers=_auth(app),
                json={
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {
                        "name": "pantheon_ask_question",
                        "arguments": {
                            "title": "Scope",
                            "questions": [
                                {
                                    "id": "scope",
                                    "prompt": "Which scope?",
                                    "options": [
                                        {"id": "a", "label": "A"},
                                        {"id": "b", "label": "B"},
                                    ],
                                }
                            ],
                        },
                    },
                },
            )
        body = response.json()
        text = body["result"]["content"][0]["text"]
        parsed = json.loads(text)
        assert parsed["outcome"]["outcome"] == "answered"
        assert parsed["outcome"]["answers"] == [
            {"questionId": "scope", "selectedOptionIds": ["b"]}
        ]
        app.state.hub.create_interrupt.assert_awaited_once()
        app.state.hub.wait.assert_awaited_once()


@pytest.mark.asyncio
async def test_acp_ask_question_uses_shared_path(tmp_path: Path, patch_setup_ready) -> None:
    fake = Path(__file__).with_name("fake_acp.py")
    patch_setup_ready(tmp_path, fake)
    app = create_app(_settings(tmp_path, 8786))
    async with app.router.lifespan_context(app):
        await _ready(app)
        _mock_hub_resolve(app, {"answers": {"q1": ["opt1"]}})
        result = await app.state.acp.hitl_handler(
            "cursor/ask_question",
            {
                "sessionId": "sess-acp",
                "questions": [
                    {
                        "id": "q1",
                        "prompt": "Pick",
                        "options": [{"id": "opt1", "label": "One"}],
                    }
                ],
            },
        )
        assert result["outcome"]["outcome"] == "answered"
        assert result["outcome"]["answers"] == [
            {"questionId": "q1", "selectedOptionIds": ["opt1"]}
        ]
        app.state.hub.create_interrupt.assert_awaited_once()
        app.state.hub.wait.assert_awaited_once()


@pytest.mark.asyncio
async def test_ask_question_fails_hard_without_hub(tmp_path: Path, patch_setup_ready) -> None:
    fake = Path(__file__).with_name("fake_acp.py")
    patch_setup_ready(tmp_path, fake)
    app = create_app(_settings(tmp_path, 8787))
    async with app.router.lifespan_context(app):
        await _ready(app)
        assert app.state.hub.base_url is None
        result = await app.state.acp.hitl_handler(
            "cursor/ask_question",
            {
                "sessionId": "sess-acp",
                "questions": [
                    {
                        "id": "q1",
                        "prompt": "Pick",
                        "options": [{"id": "opt1", "label": "One"}],
                    }
                ],
            },
        )
        assert result["outcome"]["outcome"] == "cancelled"
        assert "hub" in str(result["outcome"].get("reason", "")).lower()
