from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import pytest

from pantheon_cursor.app import create_app
from pantheon_cursor.config import Settings
from pantheon_cursor.cursor_runtime import plans_dir_for_workspace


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


async def _ready(app: Any) -> None:
    for _ in range(200):
        if app.state.acp.status == "ready":
            return
        await asyncio.sleep(0.01)
    raise AssertionError(f"ACP status={app.state.acp.status!r} detail={app.state.acp.detail!r}")


@pytest.mark.asyncio
async def test_create_plan_emits_plan_link_when_agent_supplies_path(
    tmp_path: Path, patch_setup_ready
) -> None:
    fake = Path(__file__).with_name("fake_acp.py")
    patch_setup_ready(tmp_path, fake)
    app = create_app(_settings(tmp_path, 8771))
    async with app.router.lifespan_context(app):
        await _ready(app)
        emit = AsyncMock()
        app.state.acp.emit_plan_link = emit  # type: ignore[method-assign]
        plans = plans_dir_for_workspace(tmp_path)
        plans.mkdir(parents=True)
        (plans / "ship_abcd1234.plan.md").write_text("# Ship\n", encoding="utf-8")
        result = await app.state.acp.hitl_handler(
            "cursor/create_plan",
            {
                "sessionId": "sess-plan",
                "name": "Ship it",
                "overview": "Do work",
                "plan": "# Ship\n\nDo work",
                "path": r"C:\Users\me\.cursor\plans\ship_abcd1234.plan.md",
                "todos": [
                    {"id": "t1", "content": "Scaffold", "status": "pending"},
                ],
            },
        )
        assert result["outcome"]["outcome"] == "accepted"
        assert "ship_abcd1234.plan.md" in str(result["outcome"].get("planUri") or "")
        emit.assert_awaited_once()
        kwargs = emit.await_args.kwargs
        assert kwargs["todos"] == [{"id": "t1", "content": "Scaffold", "status": "pending"}]
        assert "ship_abcd1234.plan.md" in kwargs["plan_uri"]
        assert str(tmp_path.resolve()).replace("\\", "/") in kwargs["plan_uri"].replace("\\", "/")


@pytest.mark.asyncio
async def test_create_plan_without_uri_accepts_without_link(
    tmp_path: Path, patch_setup_ready
) -> None:
    fake = Path(__file__).with_name("fake_acp.py")
    patch_setup_ready(tmp_path, fake)
    app = create_app(_settings(tmp_path, 8772))
    async with app.router.lifespan_context(app):
        await _ready(app)
        emit = AsyncMock()
        emit_error = AsyncMock()
        schedule = AsyncMock()
        app.state.acp.emit_plan_link = emit  # type: ignore[method-assign]
        app.state.acp.emit_error = emit_error  # type: ignore[method-assign]
        app.state.acp.schedule_prompt = schedule  # type: ignore[method-assign]
        plans_dir_for_workspace(tmp_path).mkdir(parents=True)
        result = await app.state.acp.hitl_handler(
            "cursor/create_plan",
            {
                "sessionId": "sess-plan",
                "name": "No path",
                "plan": "# Hello",
                "todos": [{"id": "q", "content": "Scope", "status": "pending"}],
            },
        )
        assert result["outcome"]["outcome"] == "accepted"
        assert "planUri" not in result["outcome"]
        emit.assert_not_awaited()
        emit_error.assert_not_awaited()
        schedule.assert_not_awaited()
