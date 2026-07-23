from pantheon_cursor.hitl_payload import (
    hitl_summary,
    is_read_only_permission,
    omit_null_plan,
    permission_allow_once_option_id,
)


def test_hitl_summary_uses_tool_call_path() -> None:
    summary = hitl_summary(
        "session/request_permission",
        {
            "toolCall": {
                "title": "read_file",
                "rawInput": {"path": "agents/cursor/README.md"},
            }
        },
    )
    assert summary == "read_file — agents/cursor/README.md"


def test_hitl_summary_uses_command() -> None:
    summary = hitl_summary(
        "session/request_permission",
        {
            "toolCall": {
                "title": "Shell",
                "kind": "execute",
                "rawInput": {"command": "ls"},
            }
        },
    )
    assert summary == "Shell — ls"


def test_hitl_summary_falls_back_for_permission() -> None:
    assert hitl_summary("session/request_permission", {}) == "Cursor needs permission to continue"


def test_is_read_only_permission_by_kind() -> None:
    assert is_read_only_permission({"toolCall": {"kind": "read", "title": "Read"}}) is True
    assert is_read_only_permission({"toolCall": {"kind": "search", "title": "Grep"}}) is True
    assert is_read_only_permission({"toolCall": {"kind": "edit", "title": "Edit"}}) is False


def test_is_read_only_permission_by_title() -> None:
    assert is_read_only_permission({"toolCall": {"title": "grep"}}) is True
    assert is_read_only_permission({"toolCall": {"title": "read_file"}}) is True
    assert is_read_only_permission({"toolCall": {"title": "Shell"}}) is False
    assert is_read_only_permission({}) is False


def test_permission_allow_once_option_id() -> None:
    assert (
        permission_allow_once_option_id(
            {
                "options": [
                    {"optionId": "reject-once", "label": "Reject"},
                    {"optionId": "allow-once", "label": "Allow once"},
                ]
            }
        )
        == "allow-once"
    )
    assert permission_allow_once_option_id({"options": [{"id": "allow", "label": "Allow"}]}) == "allow"
    assert permission_allow_once_option_id({}) == "allow-once"


def test_omit_null_plan() -> None:
    assert "plan" not in omit_null_plan({"plan": None, "kind": "permission"})
    assert omit_null_plan({"plan": {"steps": []}})["plan"] == {"steps": []}
