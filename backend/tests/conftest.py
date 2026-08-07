from __future__ import annotations

import sys
from pathlib import Path

import pytest

import pantheon_cursor.app as app_mod


@pytest.fixture
def patch_setup_ready(monkeypatch: pytest.MonkeyPatch):
    def _apply(workspace: Path, fake: Path) -> None:
        async def ready_setup(*_args, **_kwargs):
            return {
                "runtime": "ready",
                "auth": "ready",
                "detail": "test",
                "seed": "ready",
                "workspaceAgentDir": str(workspace / "bin" / "cursor-agent"),
            }

        monkeypatch.setattr(app_mod, "setup_status", ready_setup)
        monkeypatch.setattr(
            app_mod,
            "workspace_cli_argv",
            lambda _ws: (sys.executable, "-u", str(fake)),
        )

    return _apply
