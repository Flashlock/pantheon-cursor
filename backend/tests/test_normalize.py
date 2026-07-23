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
