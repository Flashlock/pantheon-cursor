from __future__ import annotations

DEFAULT_CHAT_TITLE = "New chat"
DEFAULT_TITLE_MAX_LEN = 60


def is_default_chat_title(title: str | None) -> bool:
    return not title or title.strip().lower() == DEFAULT_CHAT_TITLE.lower()


def title_from_prompt(text: str, max_len: int = DEFAULT_TITLE_MAX_LEN) -> str:
    line = " ".join(text.strip().split())
    if not line:
        return DEFAULT_CHAT_TITLE
    if len(line) <= max_len:
        return line
    return f"{line[: max_len - 1].rstrip()}…"
