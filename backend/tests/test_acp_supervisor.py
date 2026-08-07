from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Any

import pytest

import pantheon_cursor.acp.process as process_mod
from pantheon_cursor.acp.process import AcpClient, AcpUnavailable


@pytest.mark.asyncio
async def test_empty_argv_degrades_with_sandbox_message(tmp_path: Path) -> None:
    async def hitl(_method, _params):
        return {"outcome": {"outcome": "cancelled"}}

    client = AcpClient((), tmp_path, hitl)
    await client.start()
    try:
        assert client.status == "degraded"
        assert "WORKSPACE/bin/cursor-agent" in (client.detail or "")
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_spawn_jails_home_to_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = Path(__file__).with_name("fake_acp.py")
    captured: dict[str, Any] = {}

    async def fake_exec(*args: Any, **kwargs: Any):
        captured["env"] = kwargs.get("env")
        return await real_exec(*args, **kwargs)

    real_exec = asyncio.create_subprocess_exec
    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)

    async def hitl(_method, _params):
        return {"outcome": {"outcome": "cancelled"}}

    client = AcpClient((sys.executable, "-u", str(fake)), tmp_path, hitl)
    await client.start()
    try:
        assert client.status == "ready"
        env = captured["env"]
        assert env is not None
        assert env["HOME"] == str(tmp_path.resolve())
        assert env.get("USERNAME") == "pantheon"
        assert "CURSOR_API_KEY" not in env or env["CURSOR_API_KEY"]
        if sys.platform == "win32":
            assert env["USERPROFILE"] == str(tmp_path.resolve())
            assert env["APPDATA"] == str(tmp_path.resolve() / "AppData" / "Roaming")
            assert env["LOCALAPPDATA"] == str(tmp_path.resolve() / "AppData" / "Local")
    finally:
        await client.close()


@pytest.fixture
def short_reconnect(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        process_mod,
        "RECONNECT_DELAYS_SECONDS",
        (0.05, 0.05, 0.05, 0.05, 0.05),
    )


@pytest.mark.asyncio
async def test_set_mode_keeps_options_and_updates_current(tmp_path: Path) -> None:
    fake = Path(__file__).with_name("fake_acp.py")

    async def hitl(_method, _params):
        return {"outcome": {"outcome": "cancelled"}}

    client = AcpClient((sys.executable, "-u", str(fake)), tmp_path, hitl)
    await client.start()
    try:
        created = await client.new_session()
        session_id = created["sessionId"]
        assert created["configOptions"]
        snapshot = await client.set_mode(session_id, "plan")
        assert snapshot["modes"]["currentModeId"] == "plan"
        assert len(snapshot["configOptions"]) >= 2
        mode_opt = next(item for item in snapshot["configOptions"] if item["id"] == "mode")
        assert mode_opt["currentValue"] == "plan"
        loaded = await client.load_session(session_id)
        assert loaded["modes"]["currentModeId"] == "plan"
        assert len(loaded["configOptions"]) >= 2
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_current_mode_update_does_not_clear_options(tmp_path: Path) -> None:
    fake = Path(__file__).with_name("fake_acp.py")

    async def hitl(_method, _params):
        return {"outcome": {"outcome": "cancelled"}}

    client = AcpClient((sys.executable, "-u", str(fake)), tmp_path, hitl)
    await client.start()
    try:
        created = await client.new_session()
        session_id = created["sessionId"]
        await client._on_notification(
            "session/update",
            {
                "sessionId": session_id,
                "update": {"sessionUpdate": "current_mode_update", "currentModeId": "ask"},
            },
        )
        state = client._sessions[session_id].state
        assert state["modes"]["currentModeId"] == "ask"
        assert len(state["configOptions"]) >= 2
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_transport_death_marks_reconnecting_and_recovers(
    tmp_path: Path, short_reconnect
) -> None:
    fake = Path(__file__).with_name("fake_acp.py")

    async def hitl(_method, _params):
        return {"outcome": {"outcome": "cancelled"}}

    rehydrated: list[str] = []

    async def list_ids() -> list[str]:
        return list(rehydrated)

    client = AcpClient((sys.executable, "-u", str(fake)), tmp_path, hitl)
    client.list_rehydrate_session_ids = list_ids
    await client.start()
    try:
        created = await client.new_session()
        session_id = created["sessionId"]
        rehydrated.append(session_id)
        assert client.status == "ready"
        old = client.process
        assert old is not None
        old.kill()
        await old.wait()

        saw_reconnecting = False
        for _ in range(80):
            if client.status == "reconnecting":
                saw_reconnecting = True
            if client.status == "ready" and client.process is not None and client.process is not old:
                break
            await asyncio.sleep(0.05)
        else:
            pytest.fail(f"ACP did not recover; status={client.status!r} detail={client.detail!r}")

        assert saw_reconnecting or client.status == "ready"
        assert client.status == "ready"
        loaded = await client.load_session(session_id)
        assert loaded["sessionId"] == session_id
        assert loaded.get("configOptions") or loaded.get("modes")
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_ready_raises_unavailable_while_reconnecting(
    tmp_path: Path, short_reconnect
) -> None:
    fake = Path(__file__).with_name("fake_acp.py")

    async def hitl(_method, _params):
        return {"outcome": {"outcome": "cancelled"}}

    client = AcpClient((sys.executable, "-u", str(fake)), tmp_path, hitl)
    await client.start()
    try:
        assert client.status == "ready"
        # Simulate disconnect path without waiting for full recovery budget.
        client.status = "reconnecting"
        client.detail = "ACP process closed stdout"
        client.rpc = None
        with pytest.raises(AcpUnavailable) as excinfo:
            client._ready()
        assert excinfo.value.acp_status == "reconnecting"
    finally:
        await client.close()
