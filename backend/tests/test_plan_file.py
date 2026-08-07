from __future__ import annotations

from pathlib import Path

import pytest

from pantheon_cursor.cursor_runtime import plans_dir_for_workspace
from pantheon_cursor.plan_file import (
    PlanFileError,
    parse_plan_markdown,
    read_plan_file,
    resolve_plans_path,
)


SAMPLE = """<!-- 87162d26-0b19-4fd8-8547-fb04e6a7f586 -->
---
todos:
  - id: "pantheon-skeleton"
    content: "manifest.json, OpenAPI"
    status: pending
  - id: "sqlite-domain"
    content: "SQLite schema"
    status: in_progress
isProject: false
---
# Z4 Phase 1

Do the work.
"""


def test_parse_plan_markdown() -> None:
    parsed = parse_plan_markdown(SAMPLE)
    assert parsed.session_id == "87162d26-0b19-4fd8-8547-fb04e6a7f586"
    assert parsed.name == "Z4 Phase 1"
    assert "Do the work" in parsed.body
    assert len(parsed.todos) == 2
    assert parsed.todos[0]["id"] == "pantheon-skeleton"
    assert parsed.todos[1]["status"] == "in_progress"


def test_resolve_plans_path_requires_plans_dir(tmp_path: Path) -> None:
    plans = tmp_path / "plans"
    plans.mkdir()
    target = plans / "demo_abcd1234.plan.md"
    target.write_text(SAMPLE, encoding="utf-8")
    resolved = resolve_plans_path(str(target), plans_dir=plans)
    assert resolved == target.resolve()
    with pytest.raises(PlanFileError, match="escapes"):
        resolve_plans_path(str(tmp_path / "other.plan.md"), plans_dir=plans)


def test_read_plan_file(tmp_path: Path) -> None:
    plans = tmp_path / "plans"
    plans.mkdir()
    target = plans / "demo_abcd1234.plan.md"
    target.write_text(SAMPLE, encoding="utf-8")
    result = read_plan_file(str(target), plans_dir=plans)
    assert result["sessionId"] == "87162d26-0b19-4fd8-8547-fb04e6a7f586"
    assert result["todos"][0]["content"] == "manifest.json, OpenAPI"
    assert "Do the work" in result["body"]


def test_plans_dir_under_workspace(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    plans = plans_dir_for_workspace(workspace)
    assert plans == workspace / ".cursor" / "plans"
    plans.mkdir(parents=True)
    target = plans / "demo_abcd1234.plan.md"
    target.write_text(SAMPLE, encoding="utf-8")
    result = read_plan_file(str(target), plans_dir=plans)
    assert result["name"] == "Z4 Phase 1"
