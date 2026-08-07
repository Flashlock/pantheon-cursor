from __future__ import annotations

from pantheon_cursor.plan_contract import accepted_create_plan_outcome, resolve_create_plan


def test_resolve_create_plan_with_uri_and_todos() -> None:
    view = resolve_create_plan(
        {
            "sessionId": "sess-1",
            "name": "Ship it",
            "overview": "Do work",
            "plan": "# Ship\n\nDo work",
            "path": r"C:\Users\me\.cursor\plans\ship_abcd1234.plan.md",
            "toolCallId": "tc1",
            "todos": [
                {"id": "t1", "content": "Scaffold", "status": "pending"},
                {"id": "t2", "content": "Test", "status": "in_progress"},
            ],
        }
    )
    assert view.session_id == "sess-1"
    assert view.name == "Ship it"
    assert "Do work" in view.plan
    assert view.plan_uri and "ship_abcd1234.plan.md" in view.plan_uri
    assert view.overview == "Do work"
    assert view.tool_call_id == "tc1"
    assert len(view.todos) == 2
    outcome = accepted_create_plan_outcome(view)
    assert outcome["outcome"]["outcome"] == "accepted"
    assert "ship_abcd1234.plan.md" in str(outcome["outcome"]["planUri"])


def test_resolve_create_plan_without_uri_still_accepted() -> None:
    view = resolve_create_plan(
        {
            "sessionId": "sess-1",
            "name": "No path yet",
            "plan": "# Hello",
            "todos": [{"id": "a", "content": "Ask scope", "status": "pending"}],
        }
    )
    assert view.plan_uri is None
    assert view.name == "No path yet"
    assert len(view.todos) == 1
    outcome = accepted_create_plan_outcome(view)
    assert outcome["outcome"]["outcome"] == "accepted"
    assert "planUri" not in outcome["outcome"]


def test_resolve_create_plan_defaults_name() -> None:
    view = resolve_create_plan({"sessionId": "s", "plan": "# Body"})
    assert view.name == "Plan"
    assert view.plan_uri is None
