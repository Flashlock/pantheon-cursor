from __future__ import annotations

import json
import logging
import re
from typing import Any

log = logging.getLogger(__name__)

_FILE_TOOL_PATTERN = re.compile(r"edit|write|replace|patch|apply|str_replace", re.I)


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


def _extract_path(payload: Any) -> str | None:
    if not isinstance(payload, dict):
        return None
    for key in ("path", "file_path", "target_file", "filePath"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _extract_preview(text: str | None, limit: int = 12) -> str | None:
    if not text or not text.strip():
        return None
    lines = text.splitlines()[:limit]
    return "\n".join(lines).strip() or None


def _looks_like_file_tool(name: str | None) -> bool:
    return bool(name and _FILE_TOOL_PATTERN.search(name))


def _maybe_file_change(update: dict[str, Any], session_id: Any) -> dict[str, Any] | None:
    name = str(update.get("title") or update.get("name") or "")
    raw_input = update.get("rawInput") or update.get("input")
    raw_output = update.get("rawOutput") or update.get("output")
    path = _extract_path(raw_input)
    if not path:
        path = _extract_path(raw_output)
    if not path and isinstance(raw_input, str):
        try:
            parsed = json.loads(raw_input)
            path = _extract_path(parsed)
        except json.JSONDecodeError:
            pass
    if not path and not _looks_like_file_tool(name):
        return None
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
    preview = _extract_preview(preview_source)
    return {
        "type": "file_change",
        "path": path or "unknown",
        "preview": preview,
        "title": name or None,
        "sessionId": session_id,
        "raw": update,
    }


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
            return {
                "type": "tool_call",
                "name": update.get("title") or update.get("name"),
                "input": update.get("rawInput") or update.get("input"),
                "sessionId": session_id,
                "raw": update,
            }
        if kind == "tool_call_update":
            file_change = _maybe_file_change(update, session_id)
            if file_change:
                return file_change
            return {
                "type": "tool_result",
                "name": update.get("title") or update.get("name"),
                "output": update.get("rawOutput") or update.get("output") or content,
                "sessionId": session_id,
                "raw": update,
            }
        if kind == "plan":
            return {"type": "plan", "plan": update.get("entries") or content, "sessionId": session_id}
        if kind == "config_option_update":
            return {
                "type": "config",
                "configOptions": update.get("configOptions") or update.get("options") or [],
                "sessionId": session_id,
                "raw": update,
            }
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
