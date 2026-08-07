from pantheon_cursor.plan_uri import extract_plan_uri, normalize_plan_uri


def test_extract_plan_uri_from_explicit_fields() -> None:
    assert extract_plan_uri({"planUri": "file:///Users/me/.cursor/plans/ship_ab12cd34.plan.md"}) == (
        "/Users/me/.cursor/plans/ship_ab12cd34.plan.md"
    )
    assert extract_plan_uri({"path": r"C:\Users\me\.cursor\plans\ship_ab12cd34.plan.md"}) == (
        "C:/Users/me/.cursor/plans/ship_ab12cd34.plan.md"
    )


def test_extract_plan_uri_from_saved_message() -> None:
    text = "Plan saved to file:///tmp/.cursor/plans/refactor_tabs_9f3a1b2c.plan.md"
    assert extract_plan_uri(text) == "/tmp/.cursor/plans/refactor_tabs_9f3a1b2c.plan.md"


def test_extract_plan_uri_from_nested_tool_output() -> None:
    found = extract_plan_uri(
        {
            "rawOutput": {
                "message": "Wrote plan to /home/u/.cursor/plans/demo_deadbeef.plan.md",
            }
        }
    )
    assert found == "/home/u/.cursor/plans/demo_deadbeef.plan.md"


def test_normalize_windows_file_uri() -> None:
    assert normalize_plan_uri("file:///C:/Users/me/.cursor/plans/x_12345678.plan.md") == (
        "C:/Users/me/.cursor/plans/x_12345678.plan.md"
    )


def test_extract_returns_none_without_plan_path() -> None:
    assert extract_plan_uri({"name": "Ship", "plan": "# Hello"}) is None
