from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import pytest

from pantheon_cursor.app import create_app
from pantheon_cursor.config import Settings
from pantheon_cursor.cursor_runtime import plans_dir_for_workspace
from pantheon_cursor.plan_recover import (
    coerce_plan_uri,
    extract_plan_path_hint,
    find_recent_plan_uri,
    parse_plan_path_candidate,
    resolve_existing_plan_uri,
)


def test_parse_plan_path_with_spaces() -> None:
    assert parse_plan_path_candidate(".cursor/plans/Z4 Phase 1-abcd1234.plan.md") == (
        ".cursor/plans/Z4 Phase 1-abcd1234.plan.md"
    )
    assert parse_plan_path_candidate("Z4 Phase 1-abcd1234.plan.md") == "Z4 Phase 1-abcd1234.plan.md"
    assert parse_plan_path_candidate("Here: `.cursor/plans/Z4 Phase 1-abcd1234.plan.md`") == (
        ".cursor/plans/Z4 Phase 1-abcd1234.plan.md"
    )


def test_coerce_and_resolve_plan_uri(tmp_path: Path) -> None:
    plans = plans_dir_for_workspace(tmp_path)
    plans.mkdir(parents=True)
    target = plans / "Z4 Phase 1-abcd1234.plan.md"
    target.write_text("# Plan\n", encoding="utf-8")
    expected = str(target.resolve()).replace("\\", "/")
    assert coerce_plan_uri(".cursor/plans/Z4 Phase 1-abcd1234.plan.md", plans_dir=plans) == expected
    assert coerce_plan_uri("Z4 Phase 1-abcd1234.plan.md", plans_dir=plans) == expected
    assert (
        coerce_plan_uri(
            r"C:\Users\me\.cursor\plans\Z4 Phase 1-abcd1234.plan.md",
            plans_dir=plans,
        )
        == expected
    )
    assert coerce_plan_uri("missing.plan.md", plans_dir=plans) == str(
        (plans / "missing.plan.md").resolve()
    ).replace("\\", "/")
    assert resolve_existing_plan_uri("missing.plan.md", plans_dir=plans) is None
    assert resolve_existing_plan_uri("Z4 Phase 1-abcd1234.plan.md", plans_dir=plans) == expected


def test_extract_plan_path_hint_relative_and_bare() -> None:
    assert extract_plan_path_hint({"path": ".cursor/plans/ship_abcd1234.plan.md"}) == (
        ".cursor/plans/ship_abcd1234.plan.md"
    )
    assert extract_plan_path_hint({"path": "ship_abcd1234.plan.md"}) == "ship_abcd1234.plan.md"
    assert extract_plan_path_hint({"name": "Ship", "plan": "# Hello"}) is None


def test_find_recent_plan_uri(tmp_path: Path) -> None:
    plans = plans_dir_for_workspace(tmp_path)
    plans.mkdir(parents=True)
    old = plans / "old_abcd1234.plan.md"
    old.write_text("# Old\n", encoding="utf-8")
    time.sleep(0.02)
    newest = plans / "Z4 Phase 1-abcd1234.plan.md"
    newest.write_text("# New\n", encoding="utf-8")
    found = find_recent_plan_uri(plans, name_hint="Z4 Phase 1")
    assert found is not None
    assert "Z4 Phase 1-abcd1234.plan.md" in found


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
    raise AssertionError(f"ACP status={app.state.acp.status!r}")


@pytest.mark.asyncio
async def test_create_plan_relative_path_emits_link(tmp_path: Path, patch_setup_ready) -> None:
    fake = Path(__file__).with_name("fake_acp.py")
    patch_setup_ready(tmp_path, fake)
    app = create_app(_settings(tmp_path, 8781))
    async with app.router.lifespan_context(app):
        await _ready(app)
        acp = app.state.acp
        emit = AsyncMock()
        schedule = AsyncMock()
        acp.emit_plan_link = emit  # type: ignore[method-assign]
        acp.schedule_prompt = schedule  # type: ignore[method-assign]
        plans = plans_dir_for_workspace(tmp_path)
        plans.mkdir(parents=True)
        path = plans / "ship_abcd1234.plan.md"
        path.write_text("# Ship\n", encoding="utf-8")
        result = await acp.hitl_handler(
            "cursor/create_plan",
            {
                "sessionId": "sess-plan",
                "name": "Ship it",
                "plan": "# Ship",
                "path": ".cursor/plans/ship_abcd1234.plan.md",
            },
        )
        assert result["outcome"]["outcome"] == "accepted"
        assert "ship_abcd1234.plan.md" in str(result["outcome"].get("planUri") or "")
        emit.assert_awaited_once()
        assert "ship_abcd1234.plan.md" in emit.await_args.kwargs["plan_uri"]
        schedule.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_plan_basename_emits_link(tmp_path: Path, patch_setup_ready) -> None:
    fake = Path(__file__).with_name("fake_acp.py")
    patch_setup_ready(tmp_path, fake)
    app = create_app(_settings(tmp_path, 8782))
    async with app.router.lifespan_context(app):
        await _ready(app)
        acp = app.state.acp
        emit = AsyncMock()
        acp.emit_plan_link = emit  # type: ignore[method-assign]
        plans = plans_dir_for_workspace(tmp_path)
        plans.mkdir(parents=True)
        (plans / "bare_abcd1234.plan.md").write_text("# Bare\n", encoding="utf-8")
        result = await acp.hitl_handler(
            "cursor/create_plan",
            {
                "sessionId": "sess-plan",
                "name": "Bare",
                "plan": "# Bare",
                "path": "bare_abcd1234.plan.md",
            },
        )
        assert result["outcome"]["outcome"] == "accepted"
        emit.assert_awaited_once()
        assert "bare_abcd1234.plan.md" in emit.await_args.kwargs["plan_uri"]


@pytest.mark.asyncio
async def test_create_plan_host_path_coerces_to_workspace(
    tmp_path: Path, patch_setup_ready
) -> None:
    fake = Path(__file__).with_name("fake_acp.py")
    patch_setup_ready(tmp_path, fake)
    app = create_app(_settings(tmp_path, 8783))
    async with app.router.lifespan_context(app):
        await _ready(app)
        acp = app.state.acp
        emit = AsyncMock()
        acp.emit_plan_link = emit  # type: ignore[method-assign]
        plans = plans_dir_for_workspace(tmp_path)
        plans.mkdir(parents=True)
        (plans / "ship_abcd1234.plan.md").write_text("# Ship\n", encoding="utf-8")
        result = await acp.hitl_handler(
            "cursor/create_plan",
            {
                "sessionId": "sess-plan",
                "name": "Ship it",
                "plan": "# Ship",
                "path": r"C:\Users\me\.cursor\plans\ship_abcd1234.plan.md",
            },
        )
        assert result["outcome"]["outcome"] == "accepted"
        uri = str(result["outcome"].get("planUri") or "")
        assert "ship_abcd1234.plan.md" in uri
        assert str(tmp_path.resolve()).replace("\\", "/") in uri.replace("\\", "/")
        emit.assert_awaited_once()


@pytest.mark.asyncio
async def test_create_plan_no_path_uses_recent_disk_file(
    tmp_path: Path, patch_setup_ready
) -> None:
    fake = Path(__file__).with_name("fake_acp.py")
    patch_setup_ready(tmp_path, fake)
    app = create_app(_settings(tmp_path, 8784))
    async with app.router.lifespan_context(app):
        await _ready(app)
        acp = app.state.acp
        emit = AsyncMock()
        schedule = AsyncMock()
        acp.emit_plan_link = emit  # type: ignore[method-assign]
        acp.schedule_prompt = schedule  # type: ignore[method-assign]
        plans = plans_dir_for_workspace(tmp_path)
        plans.mkdir(parents=True)
        path = plans / "Z4 Phase 1-abcd1234.plan.md"
        path.write_text("# Z4\n", encoding="utf-8")
        result = await acp.hitl_handler(
            "cursor/create_plan",
            {
                "sessionId": "sess-plan",
                "name": "Z4 Phase 1",
                "plan": "# Body",
                "todos": [{"id": "t1", "content": "Do", "status": "pending"}],
            },
        )
        assert result["outcome"]["outcome"] == "accepted"
        assert "Z4 Phase 1-abcd1234.plan.md" in str(result["outcome"].get("planUri") or "")
        emit.assert_awaited_once()
        schedule.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_plan_no_path_empty_plans_no_recover_prompt(
    tmp_path: Path, patch_setup_ready
) -> None:
    fake = Path(__file__).with_name("fake_acp.py")
    patch_setup_ready(tmp_path, fake)
    app = create_app(_settings(tmp_path, 8785))
    async with app.router.lifespan_context(app):
        await _ready(app)
        acp = app.state.acp
        emit = AsyncMock()
        schedule = AsyncMock()
        acp.emit_plan_link = emit  # type: ignore[method-assign]
        acp.schedule_prompt = schedule  # type: ignore[method-assign]
        plans_dir_for_workspace(tmp_path).mkdir(parents=True)
        result = await acp.hitl_handler(
            "cursor/create_plan",
            {
                "sessionId": "sess-plan",
                "name": "No path",
                "plan": "# Hello",
            },
        )
        assert result["outcome"]["outcome"] == "accepted"
        assert "planUri" not in result["outcome"]
        emit.assert_not_awaited()
        schedule.assert_not_awaited()
