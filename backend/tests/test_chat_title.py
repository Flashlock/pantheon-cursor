from pantheon_cursor.chat_title import is_default_chat_title, title_from_prompt


def test_title_from_prompt_truncates_and_collapses_whitespace() -> None:
    assert title_from_prompt("  hello   world  ") == "hello world"
    long = "a" * 80
    titled = title_from_prompt(long, max_len=60)
    assert titled.endswith("…")
    assert len(titled) == 60


def test_default_chat_title_detection() -> None:
    assert is_default_chat_title("New chat")
    assert is_default_chat_title("new chat")
    assert is_default_chat_title("")
    assert is_default_chat_title(None)
    assert not is_default_chat_title("About README")
