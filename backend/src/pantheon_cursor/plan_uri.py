from __future__ import annotations

import re
from typing import Any
from urllib.parse import unquote, urlparse

_PLAN_PATH = re.compile(
    r"(?P<uri>file://[^\s\"'<>]+\.plan\.md)"
    r"|(?P<win>(?:[A-Za-z]:|\\\\)[^\s\"'<>]+\.plan\.md)"
    # Require a real path root so ".cursor/plans/..." is not truncated to "/plans/...".
    r"|(?P<unix>(?<![.\w])/(?:[^\s\"'<>]+/)+[^\s\"'<>]+\.plan\.md)",
    re.IGNORECASE,
)

_PATH_KEYS = ("planUri", "uri", "filePath", "file_path", "path", "planPath", "plan_path")


def normalize_plan_uri(value: str) -> str:
    text = value.strip().strip("`'\"")
    if text.lower().startswith("file:"):
        parsed = urlparse(text)
        path = unquote(parsed.path or "")
        # file:///C:/... on Windows → /C:/... ; normalize to C:/...
        if re.match(r"^/[A-Za-z]:/", path):
            path = path[1:]
        return path.replace("\\", "/") if path else text
    return text.replace("\\", "/")


def _from_string(value: str) -> str | None:
    text = value.strip()
    if not text:
        return None
    lowered = text.lower()
    if lowered.endswith(".plan.md") and (
        lowered.startswith("file:")
        or re.match(r"^[a-z]:[\\/]", text, re.I)
        or text.startswith("/")
        or text.startswith("\\\\")
    ):
        return normalize_plan_uri(text)
    match = _PLAN_PATH.search(text)
    if not match:
        return None
    raw = match.group("uri") or match.group("win") or match.group("unix")
    return normalize_plan_uri(raw) if raw else None


def _from_mapping(value: dict[str, Any]) -> str | None:
    for key in _PATH_KEYS:
        candidate = value.get(key)
        if isinstance(candidate, str):
            found = _from_string(candidate)
            if found:
                return found
    meta = value.get("_meta")
    if isinstance(meta, dict):
        found = extract_plan_uri(meta)
        if found:
            return found
    for nested_key in ("rawOutput", "rawInput", "output", "input", "content", "result", "message"):
        nested = value.get(nested_key)
        found = extract_plan_uri(nested)
        if found:
            return found
    return None


def extract_plan_uri(*sources: Any) -> str | None:
    """Return Cursor's plan file path/URI if present in any source value."""
    for source in sources:
        if source is None:
            continue
        if isinstance(source, str):
            found = _from_string(source)
            if found:
                return found
            continue
        if isinstance(source, dict):
            found = _from_mapping(source)
            if found:
                return found
            continue
        if isinstance(source, (list, tuple)):
            for item in source:
                found = extract_plan_uri(item)
                if found:
                    return found
    return None
