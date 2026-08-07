from pantheon_cursor.acp.normalize import normalize_event


def test_tool_call_emits_file_change_for_edit_tools() -> None:
    event = normalize_event(
        "session/update",
        {
            "sessionId": "s1",
            "update": {
                "sessionUpdate": "tool_call",
                "title": "str_replace",
                "rawInput": {"path": "src/App.tsx", "old_string": "a", "new_string": "b"},
            },
        },
    )
    assert event["type"] == "file_change"
    assert event["path"] == "src/App.tsx"
    assert event["title"] == "str_replace"


def test_tool_call_update_emits_file_change_with_preview() -> None:
    event = normalize_event(
        "session/update",
        {
            "sessionId": "s1",
            "update": {
                "sessionUpdate": "tool_call_update",
                "title": "write",
                "rawOutput": "line1\nline2\nline3",
                "rawInput": {"target_file": "README.md"},
            },
        },
    )
    assert event["type"] == "file_change"
    assert event["path"] == "README.md"
    assert event["preview"] == "line1\nline2\nline3"


def test_non_file_tool_stays_tool_call() -> None:
    event = normalize_event(
        "session/update",
        {
            "sessionId": "s1",
            "update": {
                "sessionUpdate": "tool_call",
                "title": "grep",
                "rawInput": {"pattern": "foo"},
            },
        },
    )
    assert event["type"] == "tool_call"
    assert event["name"] == "grep"


def test_hitl_omits_null_plan_and_keeps_chat_id() -> None:
    event = normalize_event(
        "pantheon/hitl",
        {
            "sessionId": "s1",
            "breakpointId": "bp1",
            "method": "session/request_permission",
            "chatId": "c1",
            "plan": None,
            "params": {"sessionId": "s1"},
        },
    )
    assert event["type"] == "hitl"
    assert event["sessionId"] == "s1"
    assert event["chatId"] == "c1"
    assert "plan" not in event


def test_hitl_keeps_computed_title_and_message() -> None:
    event = normalize_event(
        "pantheon/hitl",
        {
            "sessionId": "s1",
            "breakpointId": "bp1",
            "method": "session/request_permission",
            "title": "Cursor requests permission",
            "message": "Shell — ls",
            "params": {
                "sessionId": "s1",
                "toolCall": {"title": "Shell", "rawInput": {"command": "ls"}},
            },
        },
    )
    assert event["title"] == "Cursor requests permission"
    assert event["message"] == "Shell — ls"
    assert event["params"]["toolCall"]["title"] == "Shell"


def test_config_option_update_omits_missing_options() -> None:
    event = normalize_event(
        "session/update",
        {
            "sessionId": "s1",
            "update": {"sessionUpdate": "config_option_update"},
        },
    )
    assert event["type"] == "config"
    assert "configOptions" not in event


def test_config_option_update_keeps_nonempty_options() -> None:
    event = normalize_event(
        "session/update",
        {
            "sessionId": "s1",
            "update": {
                "sessionUpdate": "config_option_update",
                "configOptions": [{"id": "mode", "currentValue": "ask"}],
            },
        },
    )
    assert event["configOptions"][0]["id"] == "mode"


def test_plan_link_notification() -> None:
    event = normalize_event(
        "pantheon/plan_link",
        {
            "sessionId": "s1",
            "chatId": "c1",
            "planUri": "/Users/me/.cursor/plans/demo_abcd1234.plan.md",
            "name": "Demo",
            "todos": [{"id": "t1", "content": "Scaffold", "status": "pending"}],
        },
    )
    assert event["type"] == "plan_link"
    assert event["planUri"] == "/Users/me/.cursor/plans/demo_abcd1234.plan.md"
    assert event["name"] == "Demo"
    assert event["chatId"] == "c1"
    assert event["todos"] == [{"id": "t1", "content": "Scaffold", "status": "pending"}]


def test_legacy_plan_card_normalizes_to_plan_link() -> None:
    event = normalize_event(
        "pantheon/plan_card",
        {
            "sessionId": "s1",
            "planUri": "/Users/me/.cursor/plans/demo_abcd1234.plan.md",
            "name": "Demo",
        },
    )
    assert event["type"] == "plan_link"
    assert event["planUri"] == "/Users/me/.cursor/plans/demo_abcd1234.plan.md"


def test_tool_result_surfaces_plan_uri() -> None:
    event = normalize_event(
        "session/update",
        {
            "sessionId": "s1",
            "update": {
                "sessionUpdate": "tool_call_update",
                "title": "CreatePlan",
                "rawOutput": "Plan saved to file:///tmp/.cursor/plans/x_deadbeef.plan.md",
            },
        },
    )
    assert event["type"] == "tool_result"
    assert event["planUri"] == "/tmp/.cursor/plans/x_deadbeef.plan.md"


def test_file_change_path_from_locations() -> None:
    event = normalize_event(
        "session/update",
        {
            "sessionId": "s1",
            "update": {
                "sessionUpdate": "tool_call",
                "toolCallId": "tc-loc",
                "title": "Write",
                "status": "pending",
                "rawInput": {},
                "locations": [{"path": "agents/z4/src/main.py"}],
            },
        },
    )
    assert event["type"] == "file_change"
    assert event["path"] == "agents/z4/src/main.py"
    assert event["toolCallId"] == "tc-loc"
    assert event["path"] != "unknown"


def test_file_change_path_from_content_diff() -> None:
    event = normalize_event(
        "session/update",
        {
            "sessionId": "s1",
            "update": {
                "sessionUpdate": "tool_call_update",
                "title": "Edit",
                "rawInput": {},
                "content": [
                    {
                        "type": "diff",
                        "path": "README.md",
                        "oldText": "a",
                        "newText": "b",
                    }
                ],
            },
        },
    )
    assert event["type"] == "file_change"
    assert event["path"] == "README.md"


def test_pending_edit_without_path_stays_tool_call() -> None:
    event = normalize_event(
        "session/update",
        {
            "sessionId": "s1",
            "update": {
                "sessionUpdate": "tool_call",
                "title": "Write",
                "status": "pending",
                "rawInput": {},
                "locations": [],
                "content": [],
            },
        },
    )
    assert event["type"] == "tool_call"
    assert "path" not in event or event.get("path") != "unknown"


def test_terminal_edit_without_path_emits_error() -> None:
    event = normalize_event(
        "session/update",
        {
            "sessionId": "s1",
            "update": {
                "sessionUpdate": "tool_call_update",
                "toolCallId": "tc-missing",
                "title": "Write NOTES.md",
                "status": "completed",
                "rawInput": {},
                "rawOutput": "ok",
            },
        },
    )
    assert event["type"] == "error"
    assert event["toolCallId"] == "tc-missing"
    assert "missing path" in str(event["content"]).lower()
    assert "tc-missing" in str(event["content"])
    assert event.get("path") != "unknown"


def test_tool_call_update_output_without_path_fails_loud() -> None:
    event = normalize_event(
        "session/update",
        {
            "sessionId": "s1",
            "update": {
                "sessionUpdate": "tool_call_update",
                "title": "str_replace",
                "rawOutput": "done",
            },
        },
    )
    assert event["type"] == "error"
    assert "missing path" in str(event["content"]).lower()
