from __future__ import annotations

from pathlib import Path

from pantheon_cursor.acp_debug import (
    acp_debug,
    configure_acp_debug,
    format_line,
    reset_acp_debug_for_tests,
    summarize_ask_question,
    summarize_client_request,
    summarize_create_plan,
    summarize_hitl_outcome,
    summarize_permission,
)


def setup_function() -> None:
    reset_acp_debug_for_tests()


def teardown_function() -> None:
    reset_acp_debug_for_tests()


def test_summarize_ask_question() -> None:
    fields = summarize_ask_question(
        {
            "sessionId": "sess-1",
            "title": "Need input",
            "toolCallId": "call_1",
            "questions": [
                {
                    "id": "q1",
                    "prompt": "Which marketplace?",
                    "options": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}],
                    "allowMultiple": False,
                }
            ],
        }
    )
    assert fields["sessionId"] == "sess-1"
    assert fields["questions"] == 1
    assert fields["q0_id"] == "q1"
    assert fields["q0_options"] == 2
    assert "marketplace" in str(fields["q0_prompt"])


def test_summarize_permission_and_plan() -> None:
    perm = summarize_permission(
        {
            "sessionId": "s",
            "options": [{"optionId": "allow-once"}],
            "toolCall": {
                "kind": "edit",
                "title": "edit_file",
                "rawInput": {"path": "src/App.tsx"},
            },
        }
    )
    assert perm["kind"] == "edit"
    assert perm["path"] == "src/App.tsx"
    assert perm["optionCount"] == 1

    plan = summarize_create_plan(
        {
            "name": "Phase 1",
            "overview": "Build the agent",
            "todos": [{"id": "1"}, {"id": "2"}],
            "phases": [{"name": "a"}],
        }
    )
    assert plan["todos"] == 2
    assert plan["phases"] == 1


def test_summarize_client_request_dispatches() -> None:
    fields = summarize_client_request(
        "cursor/ask_question",
        {"questions": [], "title": "t"},
    )
    assert fields["method"] == "cursor/ask_question"
    assert fields["questions"] == 0


def test_summarize_hitl_outcome() -> None:
    assert summarize_hitl_outcome({"outcome": {"outcome": "answered", "answers": [1, 2]}}) == {
        "outcome": "answered",
        "answers": 2,
    }
    assert summarize_hitl_outcome({"outcome": {"outcome": "selected", "optionId": "allow-once"}})[
        "optionId"
    ] == "allow-once"


def test_format_line_is_tagged() -> None:
    line = format_line("acp.prompt_schedule", sessionId="sess")
    assert " | acp.prompt_schedule | " in line
    assert "sessionId=sess" in line


def test_acp_debug_always_writes(tmp_path: Path) -> None:
    path = configure_acp_debug(tmp_path)
    assert path == tmp_path / "acp-debug.log"
    acp_debug("acp.client_request", method="cursor/ask_question", questions=2)
    text = path.read_text(encoding="utf-8")
    assert "acp.debug_configured" in text
    assert "acp.client_request" in text
    assert "method=cursor/ask_question" in text
    assert "questions=2" in text
