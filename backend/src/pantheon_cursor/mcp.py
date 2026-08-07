from __future__ import annotations

import hmac
import secrets
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Request

from .acp_debug import acp_debug
from .operator_question import (
    OperatorQuestionError,
    format_ask_question_mcp_result,
    raise_operator_question,
    validate_questions,
)

_ASK_TOOL = "pantheon_ask_question"
_NOTIFY_TOOL = "pantheon_notify"

_ASK_TOOL_SCHEMA: dict[str, Any] = {
    "name": _ASK_TOOL,
    "description": (
        "Ask the Pantheon operator a structured multiple-choice question "
        "and wait for their answer. Use this instead of asking in chat when you need "
        "a decision (scope, A/B/C, confirmations with options)."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "questions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "prompt": {"type": "string"},
                        "allowMultiple": {"type": "boolean"},
                        "options": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "id": {"type": "string"},
                                    "label": {"type": "string"},
                                },
                                "required": ["id", "label"],
                                "additionalProperties": False,
                            },
                        },
                    },
                    "required": ["id", "prompt", "options"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["questions"],
        "additionalProperties": False,
    },
}

_NOTIFY_TOOL_SCHEMA: dict[str, Any] = {
    "name": _NOTIFY_TOOL,
    "description": (
        "Send a nonblocking status or task-complete notification "
        "to the Pantheon operator."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "message": {"type": "string"},
            "level": {
                "type": "string",
                "enum": ["info", "warning", "error"],
            },
        },
        "required": ["message"],
        "additionalProperties": False,
    },
}


class NotifyMcp:
    def __init__(self, port: int):
        self.token = secrets.token_urlsafe(32)
        self.url = f"http://127.0.0.1:{port}/mcp"
        self.router = APIRouter()
        self.router.add_api_route("/mcp", self.handle, methods=["POST"])

    def acp_config(self) -> dict[str, Any]:
        return {
            "name": "pantheon",
            "type": "http",
            "url": self.url,
            "headers": [
                {"name": "Authorization", "value": f"Bearer {self.token}"}
            ],
        }

    async def handle(
        self, request: Request, authorization: str | None = Header(default=None)
    ) -> dict[str, Any]:
        supplied = authorization[7:] if authorization and authorization.startswith("Bearer ") else ""
        if not hmac.compare_digest(supplied, self.token):
            raise HTTPException(401, "invalid MCP bearer token")
        message = await request.json()
        request_id = message.get("id")
        method = message.get("method")
        if method == "initialize":
            result = {
                "protocolVersion": "2025-03-26",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "pantheon", "version": "0.1.0"},
            }
        elif method == "notifications/initialized":
            return {}
        elif method == "tools/list":
            result = {"tools": [_NOTIFY_TOOL_SCHEMA, _ASK_TOOL_SCHEMA]}
        elif method == "tools/call":
            params = message.get("params") or {}
            tool_name = params.get("name")
            if tool_name == _NOTIFY_TOOL:
                return await self._call_notify(request, request_id, params)
            if tool_name == _ASK_TOOL:
                return await self._call_ask_question(request, request_id, params)
            return self._error(request_id, -32602, "unknown tool")
        else:
            return self._error(request_id, -32601, "method not found")
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    async def _call_notify(
        self, request: Request, request_id: Any, params: dict[str, Any]
    ) -> dict[str, Any]:
        arguments = params.get("arguments") or {}
        text = arguments.get("message")
        if not isinstance(text, str) or not text:
            return self._error(request_id, -32602, "message is required")
        await request.app.state.hub.notify(text)
        acp = request.app.state.acp
        await acp._on_notification(
            "pantheon/notify",
            {"message": text, "level": arguments.get("level", "info")},
        )
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {"content": [{"type": "text", "text": "Notification delivered"}]},
        }

    async def _call_ask_question(
        self, request: Request, request_id: Any, params: dict[str, Any]
    ) -> dict[str, Any]:
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            return self._error(request_id, -32602, "arguments must be an object")
        try:
            questions = validate_questions(arguments.get("questions"))
        except OperatorQuestionError as exc:
            return self._error(request_id, -32602, exc.reason)

        acp = request.app.state.acp
        session_id = acp._active_prompt_session_id
        if not isinstance(session_id, str) or not session_id:
            acp_debug("mcp.ask_question", outcome="error", reason="no_active_session")
            return self._error(request_id, -32000, "no_active_session")

        chat_id: str | None = None
        record = await request.app.state.index.get_by_session(session_id)
        if record is not None:
            chat_id = record.chat_id

        title = arguments.get("title")
        title_str = title.strip() if isinstance(title, str) and title.strip() else None
        acp_debug(
            "mcp.ask_question",
            sessionId=session_id,
            chatId=chat_id,
            questions=len(questions),
            title=title_str,
        )
        try:
            resolution = await raise_operator_question(
                session_id=session_id,
                chat_id=chat_id,
                title=title_str,
                questions=questions,
                hub=request.app.state.hub,
                emit_hitl=acp.emit_hitl,
            )
        except OperatorQuestionError as exc:
            acp_debug("mcp.ask_question", outcome="error", reason=exc.reason)
            return self._error(request_id, -32000, exc.reason)
        result = format_ask_question_mcp_result(resolution)
        acp_debug(
            "mcp.ask_question",
            sessionId=session_id,
            chatId=chat_id,
            outcome="resolved",
        )
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    @staticmethod
    def _error(request_id: Any, code: int, message: str) -> dict[str, Any]:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": code, "message": message},
        }
