"""TEMPORARY ACP integration debug log — remove when investigation is done.

Always on while this module exists. Writes ``{data_dir}/acp-debug.log``.

Removal checklist
-----------------
1. Delete ``backend/src/pantheon_cursor/acp_debug.py`` and
   ``backend/tests/test_acp_debug.py``.
2. Grep ``acp_debug`` / ``configure_acp_debug`` / ``REMOVEME`` and remove the
   one-liner imports/calls (expect hits only in ``app.py``, ``process.py``,
   ``rpc.py``).
3. Delete any leftover ``acp-debug.log*`` under instance data dirs (optional
   on-disk cleanup).
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

LOG_NAME = "pantheon_cursor.acp_debug"
LOG_FILENAME = "acp-debug.log"
_MAX_BYTES = 2 * 1024 * 1024
_BACKUP_COUNT = 3
_TRUNCATE = 120

_log = logging.getLogger(LOG_NAME)
_configured = False


def configure_acp_debug(data_dir: Path) -> Path:
    """Attach a file-only rotating handler; returns the log path."""
    global _configured
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / LOG_FILENAME
    _log.handlers.clear()
    _log.setLevel(logging.INFO)
    _log.propagate = False
    handler = RotatingFileHandler(
        path,
        maxBytes=_MAX_BYTES,
        backupCount=_BACKUP_COUNT,
        encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter("%(message)s"))
    _log.addHandler(handler)
    _configured = True
    acp_debug("acp.debug_configured", path=str(path))
    return path


def reset_acp_debug_for_tests() -> None:
    """Detach handlers (unit tests only)."""
    global _configured
    _log.handlers.clear()
    _configured = False


def truncate(value: Any, limit: int = _TRUNCATE) -> str:
    text = str(value).replace("\n", "\\n").replace("\r", "")
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)] + "…"


def format_fields(**fields: Any) -> str:
    parts: list[str] = []
    for key, value in fields.items():
        if value is None:
            continue
        parts.append(f"{key}={truncate(value)}")
    return " ".join(parts)


def format_line(event: str, **fields: Any) -> str:
    stamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3] + "Z"
    body = format_fields(**fields)
    return f"{stamp} | {event} | {body}" if body else f"{stamp} | {event} |"


def acp_debug(event: str, **fields: Any) -> None:
    """Write one tagged line when configured; otherwise a cheap no-op."""
    if not _configured:
        return
    _log.info(format_line(event, **fields))


def summarize_ask_question(params: dict[str, Any]) -> dict[str, Any]:
    questions = params.get("questions")
    items = questions if isinstance(questions, list) else []
    out: dict[str, Any] = {
        "sessionId": params.get("sessionId"),
        "title": params.get("title"),
        "questions": len(items),
        "toolCallId": params.get("toolCallId"),
    }
    for index, question in enumerate(items[:8]):
        if not isinstance(question, dict):
            continue
        options = question.get("options")
        option_count = len(options) if isinstance(options, list) else 0
        out[f"q{index}_id"] = question.get("id") or question.get("questionId")
        out[f"q{index}_prompt"] = question.get("prompt") or question.get("question")
        out[f"q{index}_options"] = option_count
        if question.get("allowMultiple") is not None:
            out[f"q{index}_allowMultiple"] = question.get("allowMultiple")
    return out


def summarize_permission(params: dict[str, Any]) -> dict[str, Any]:
    tool_call = params.get("toolCall")
    tool = tool_call if isinstance(tool_call, dict) else {}
    raw_input = tool.get("rawInput") if isinstance(tool.get("rawInput"), dict) else {}
    return {
        "sessionId": params.get("sessionId"),
        "toolCallId": tool.get("toolCallId") or params.get("toolCallId"),
        "kind": tool.get("kind"),
        "title": tool.get("title") or params.get("title"),
        "path": raw_input.get("path") or tool.get("path"),
        "optionCount": len(params["options"]) if isinstance(params.get("options"), list) else 0,
    }


def summarize_create_plan(params: dict[str, Any]) -> dict[str, Any]:
    todos = params.get("todos")
    phases = params.get("phases")
    return {
        "sessionId": params.get("sessionId"),
        "toolCallId": params.get("toolCallId"),
        "name": params.get("name"),
        "overview": params.get("overview"),
        "todos": len(todos) if isinstance(todos, list) else 0,
        "phases": len(phases) if isinstance(phases, list) else 0,
        "isProject": params.get("isProject"),
    }


def summarize_client_request(method: str, params: dict[str, Any]) -> dict[str, Any]:
    if method == "cursor/ask_question":
        return {"method": method, **summarize_ask_question(params)}
    if method == "cursor/create_plan":
        return {"method": method, **summarize_create_plan(params)}
    if method == "session/request_permission":
        return {"method": method, **summarize_permission(params)}
    return {"method": method, "sessionId": params.get("sessionId")}


def summarize_hitl_outcome(result: Any) -> dict[str, Any]:
    if not isinstance(result, dict):
        return {"outcome": type(result).__name__}
    outcome = result.get("outcome")
    if isinstance(outcome, dict):
        fields: dict[str, Any] = {"outcome": outcome.get("outcome")}
        if outcome.get("optionId") is not None:
            fields["optionId"] = outcome.get("optionId")
        answers = outcome.get("answers")
        if isinstance(answers, list):
            fields["answers"] = len(answers)
        if outcome.get("reason") is not None:
            fields["reason"] = outcome.get("reason")
        if outcome.get("planUri") is not None:
            fields["planUri"] = outcome.get("planUri")
        return fields
    if result.get("decision") is not None:
        return {"outcome": result.get("decision")}
    return {"outcome": "unknown"}


def capability_keys(capabilities: Any) -> str:
    if not isinstance(capabilities, dict):
        return ""
    return ",".join(sorted(str(key) for key in capabilities.keys()))
