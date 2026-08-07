from __future__ import annotations

import json
import logging
import re
from typing import Any

from pantheon_cursor.plan_uri import extract_plan_uri

log = logging.getLogger(__name__)

_FILE_TOOL_PATTERN = re.compile(r"edit|write|replace|patch|apply|str_replace", re.I)
_TERMINAL_STATUSES = frozenset({"completed", "failed", "cancelled", "canceled"})
_IN_FLIGHT_STATUSES = frozenset({"pending", "in_progress", "in-progress", "running"})
_MISSING_PATH_REASON = "missing path in rawInput, locations, and content"


def _extract_text(update: dict[str, Any], content: Any) -> Any:
    if isinstance(content, dict):
        for key in ("text", "delta", "value"):
            value = content.get(key)
            if isinstance(value, str):
                return value
            if isinstance(value, dict) and isinstance(value.get("text"), str):
                return value["text"]
    if isinstance(content, str):
        return content
    for key in ("text", "delta"):
        value = update.get(key)
        if isinstance(value, str):
            return value
    return None


def _sanitize_path(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    trimmed = value.strip()
    if not trimmed or trimmed.lower() == "unknown":
        return None
    return trimmed


def _extract_path(payload: Any) -> str | None:
    if not isinstance(payload, dict):
        return None
    for key in ("path", "file_path", "target_file", "filePath"):
        path = _sanitize_path(payload.get(key))
        if path:
            return path
    return None


def _extract_path_from_locations(locations: Any) -> str | None:
    if not isinstance(locations, list):
        return None
    for item in locations:
        if not isinstance(item, dict):
            continue
        path = _sanitize_path(item.get("path"))
        if path:
            return path
    return None


def _extract_path_from_content(content: Any) -> str | None:
    if isinstance(content, dict):
        return _sanitize_path(content.get("path"))
    if not isinstance(content, list):
        return None
    for item in content:
        if not isinstance(item, dict):
            continue
        path = _sanitize_path(item.get("path"))
        if path:
            return path
    return None


def _extract_path_from_update(update: dict[str, Any]) -> str | None:
    raw_input = update.get("rawInput") or update.get("input")
    raw_output = update.get("rawOutput") or update.get("output")
    path = _extract_path(raw_input)
    if path:
        return path
    path = _extract_path(raw_output)
    if path:
        return path
    if isinstance(raw_input, str):
        try:
            path = _extract_path(json.loads(raw_input))
            if path:
                return path
        except json.JSONDecodeError:
            pass
    if isinstance(raw_output, str):
        try:
            path = _extract_path(json.loads(raw_output))
            if path:
                return path
        except json.JSONDecodeError:
            pass
    path = _extract_path_from_locations(update.get("locations"))
    if path:
        return path
    return _extract_path_from_content(update.get("content"))


def _extract_preview(text: str | None, limit: int = 12) -> str | None:
    if not text or not text.strip():
        return None
    lines = text.splitlines()[:limit]
    return "\n".join(lines).strip() or None


def _looks_like_file_tool(name: str | None) -> bool:
    return bool(name and _FILE_TOOL_PATTERN.search(name))


def _is_terminal_tool_update(update: dict[str, Any]) -> bool:
    status = str(update.get("status") or "").strip().lower()
    if status in _TERMINAL_STATUSES:
        return True
    if status in _IN_FLIGHT_STATUSES:
        return False
    kind = str(update.get("sessionUpdate") or update.get("type") or "")
    if kind != "tool_call_update":
        return False
    if update.get("rawOutput") is not None or update.get("output") is not None:
        return True
    content = update.get("content")
    if isinstance(content, list) and content:
        return True
    if isinstance(content, dict) and content:
        return True
    return False


def _maybe_file_change(update: dict[str, Any], session_id: Any) -> dict[str, Any] | None:
    name = str(update.get("title") or update.get("name") or "")
    path = _extract_path_from_update(update)
    tool_call_id = update.get("toolCallId")
    if path:
        raw_input = update.get("rawInput") or update.get("input")
        raw_output = update.get("rawOutput") or update.get("output")
        preview_source: str | None = None
        if isinstance(raw_output, str):
            preview_source = raw_output
        elif isinstance(raw_output, dict):
            for key in ("content", "diff", "text", "preview"):
                value = raw_output.get(key)
                if isinstance(value, str) and value.strip():
                    preview_source = value
                    break
        elif isinstance(raw_input, str):
            preview_source = raw_input
        event: dict[str, Any] = {
            "type": "file_change",
            "path": path,
            "preview": _extract_preview(preview_source),
            "title": name or None,
            "sessionId": session_id,
            "raw": update,
        }
        if isinstance(tool_call_id, str) and tool_call_id.strip():
            event["toolCallId"] = tool_call_id.strip()
        return event

    if not _looks_like_file_tool(name):
        return None

    # Edit tool with no path: stay quiet while in flight; fail loud when terminal.
    if not _is_terminal_tool_update(update):
        return None

    tool_label = name or "edit"
    detail = f"Edit tool {tool_label!r} finished without a file path ({_MISSING_PATH_REASON})"
    if isinstance(tool_call_id, str) and tool_call_id.strip():
        detail = f"{detail}; toolCallId={tool_call_id.strip()}"
    error: dict[str, Any] = {
        "type": "error",
        "content": detail,
        "message": detail,
        "sessionId": session_id,
        "raw": update,
    }
    if isinstance(tool_call_id, str) and tool_call_id.strip():
        error["toolCallId"] = tool_call_id.strip()
    return error


def normalize_event(method: str, params: dict[str, Any]) -> dict[str, Any]:
    session_id = params.get("sessionId")
    if method == "session/update":
        update = params.get("update") if isinstance(params.get("update"), dict) else params
        kind = str(update.get("sessionUpdate") or update.get("type") or "")
        content = update.get("content")
        text = _extract_text(update, content)
        if kind in {"agent_message_chunk", "user_message_chunk"}:
            return {
                "type": "message",
                "role": "user" if kind.startswith("user") else "assistant",
                "text": text,
                "sessionId": session_id,
                "raw": update,
            }
        if kind in {"agent_thought_chunk", "thought"}:
            return {"type": "thought", "text": text, "sessionId": session_id, "raw": update}
        if kind == "tool_call":
            file_change = _maybe_file_change(update, session_id)
            if file_change:
                return file_change
            event = {
                "type": "tool_call",
                "name": update.get("title") or update.get("name"),
                "input": update.get("rawInput") or update.get("input"),
                "sessionId": session_id,
                "raw": update,
            }
            plan_uri = extract_plan_uri(update, update.get("rawInput"), update.get("input"), content)
            if plan_uri:
                event["planUri"] = plan_uri
            return event
        if kind == "tool_call_update":
            file_change = _maybe_file_change(update, session_id)
            if file_change:
                return file_change
            event = {
                "type": "tool_result",
                "name": update.get("title") or update.get("name"),
                "output": update.get("rawOutput") or update.get("output") or content,
                "sessionId": session_id,
                "raw": update,
            }
            plan_uri = extract_plan_uri(
                update, update.get("rawOutput"), update.get("output"), content
            )
            if plan_uri:
                event["planUri"] = plan_uri
            return event
        if kind == "plan":
            return {"type": "plan", "plan": update.get("entries") or content, "sessionId": session_id}
        if kind == "config_option_update":
            event: dict[str, Any] = {
                "type": "config",
                "sessionId": session_id,
                "raw": update,
            }
            options = update.get("configOptions")
            if options is None:
                options = update.get("options")
            # Omit when absent — never coerce missing → [] (that wiped the cache).
            if isinstance(options, list) and options:
                event["configOptions"] = options
            return event
        if kind == "current_mode_update":
            return {
                "type": "config",
                "modeId": update.get("currentModeId") or update.get("modeId"),
                "sessionId": session_id,
                "raw": update,
            }
        log.debug("unhandled session/update kind: %s", kind)
    if method == "cursor/update_todos":
        return {"type": "todos", "todos": params.get("todos", []), "sessionId": session_id}
    if method == "cursor/task":
        return {"type": "tool_call", "content": params, "sessionId": session_id}
    if method == "pantheon/prompt_complete":
        result = params.get("result")
        return {
            "type": "stop",
            "reason": result.get("stopReason") if isinstance(result, dict) else None,
            "sessionId": session_id,
        }
    if method == "pantheon/error":
        return {
            "type": "error",
            "content": params.get("message"),
            "sessionId": session_id,
        }
    if method == "pantheon/plan_link":
        event = {
            "type": "plan_link",
            "sessionId": session_id,
            "name": params.get("name"),
            "planUri": params.get("planUri"),
            "path": params.get("planUri"),
            "toolCallId": params.get("toolCallId"),
        }
        todos = params.get("todos")
        if isinstance(todos, list):
            event["todos"] = todos
        chat_id = params.get("chatId")
        if chat_id is not None:
            event["chatId"] = chat_id
        return event
    if method == "pantheon/plan_card":
        # Legacy alias → plan_link (PlanCards removed).
        return normalize_event(
            "pantheon/plan_link",
            {
                "sessionId": session_id,
                "name": params.get("name"),
                "planUri": params.get("planUri"),
                "toolCallId": params.get("toolCallId"),
                "todos": params.get("todos"),
                "chatId": params.get("chatId"),
            },
        )
    if method == "pantheon/hitl":
        payload = params.get("params") if isinstance(params.get("params"), dict) else {}
        plan = params["plan"] if "plan" in params else payload.get("plan")
        event = {
            "type": "hitl",
            "sessionId": session_id,
            "breakpointId": params.get("breakpointId"),
            "method": params.get("method"),
            "title": params.get("title") or payload.get("title"),
            "message": params.get("message") or payload.get("message") or payload.get("summary"),
            "options": params.get("options") or payload.get("options"),
            "questions": params.get("questions") or payload.get("questions"),
            "payload": params,
            "params": payload,
        }
        chat_id = params.get("chatId") or payload.get("chatId")
        if chat_id is not None:
            event["chatId"] = chat_id
        if plan is not None:
            event["plan"] = plan
        return event
    return {
        "type": "unknown",
        "content": {"method": method, "params": params},
        "method": method,
        "params": params,
        "sessionId": session_id,
    }
