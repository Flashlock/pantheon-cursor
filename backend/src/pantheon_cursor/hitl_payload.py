from __future__ import annotations

from typing import Any

_READ_ONLY_KINDS = frozenset({"read", "search"})
_READ_ONLY_NAMES = frozenset(
    {
        "read",
        "read_file",
        "grep",
        "glob",
        "list_dir",
        "search",
        "semantic_search",
        "file_search",
    }
)


def _tool_call(params: dict[str, Any]) -> dict[str, Any] | None:
    tool_call = params.get("toolCall") or params.get("tool_call")
    return tool_call if isinstance(tool_call, dict) else None


def is_read_only_permission(params: dict[str, Any]) -> bool:
    tool_call = _tool_call(params)
    if tool_call is None:
        return False
    kind = tool_call.get("kind")
    if isinstance(kind, str) and kind.strip().lower() in _READ_ONLY_KINDS:
        return True
    for key in ("title", "name"):
        value = tool_call.get(key)
        if isinstance(value, str) and value.strip().lower() in _READ_ONLY_NAMES:
            return True
    return False


def permission_allow_once_option_id(params: dict[str, Any]) -> str:
    options = params.get("options")
    if isinstance(options, list):
        for option in options:
            if not isinstance(option, dict):
                continue
            option_id = option.get("optionId") or option.get("id") or option.get("value")
            if option_id is None:
                continue
            text = str(option_id).strip().lower()
            if text in {"allow-once", "allow_once", "allowonce"}:
                return str(option_id)
        for option in options:
            if not isinstance(option, dict):
                continue
            option_id = option.get("optionId") or option.get("id") or option.get("value")
            if option_id is None:
                continue
            label = str(option.get("label") or option.get("name") or option.get("title") or option_id)
            if "allow" in label.lower() and "always" not in label.lower():
                return str(option_id)
    return "allow-once"


def hitl_summary(method: str, params: dict[str, Any]) -> str:
    for key in ("title", "message", "question", "reason", "description", "summary", "overview"):
        value = params.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    name = params.get("name")
    if method == "cursor/create_plan" and isinstance(name, str) and name.strip():
        return name.strip()

    tool_call = _tool_call(params)
    if tool_call is not None:
        title = tool_call.get("title") or tool_call.get("kind") or tool_call.get("name")
        raw = tool_call.get("rawInput") or tool_call.get("input") or {}
        path = None
        command = None
        if isinstance(raw, dict):
            path = raw.get("path") or raw.get("target_file") or raw.get("filePath") or raw.get("file_path")
            command = raw.get("command") or raw.get("cmd")
        detail = path or command
        parts = [str(part) for part in (title, detail) if part]
        if parts:
            return " — ".join(parts)

    if method == "session/request_permission":
        return "Cursor needs permission to continue"
    return "Input is required to continue"


def omit_null_plan(item: dict[str, Any]) -> dict[str, Any]:
    plan = item.get("plan")
    if plan is None and "plan" in item:
        cleaned = dict(item)
        cleaned.pop("plan", None)
        return cleaned
    return item


def plan_document_from_create_plan(params: dict[str, Any]) -> str | None:
    """Build readable markdown for cursor/create_plan HITL (name/overview/plan/todos)."""
    parts: list[str] = []
    name = params.get("name")
    if isinstance(name, str) and name.strip():
        parts.append(f"# {name.strip()}")
    overview = params.get("overview")
    if isinstance(overview, str) and overview.strip():
        parts.append(overview.strip())
    plan = params.get("plan")
    if isinstance(plan, str) and plan.strip():
        parts.append(plan.strip())
    todos = params.get("todos")
    if isinstance(todos, list):
        lines: list[str] = []
        for item in todos:
            if isinstance(item, dict):
                content = item.get("content") or item.get("title") or item.get("text")
                if isinstance(content, str) and content.strip():
                    lines.append(f"- {content.strip()}")
            elif isinstance(item, str) and item.strip():
                lines.append(f"- {item.strip()}")
        if lines:
            parts.append("## Tasks\n" + "\n".join(lines))
    if parts:
        return "\n\n".join(parts)
    return None
