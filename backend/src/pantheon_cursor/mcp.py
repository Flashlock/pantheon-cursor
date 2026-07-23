from __future__ import annotations

import hmac
import secrets
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Request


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
                "serverInfo": {"name": "pantheon-notify", "version": "0.1.0"},
            }
        elif method == "notifications/initialized":
            return {}
        elif method == "tools/list":
            result = {
                "tools": [
                    {
                        "name": "pantheon_notify",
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
                ]
            }
        elif method == "tools/call":
            params = message.get("params") or {}
            if params.get("name") != "pantheon_notify":
                return self._error(request_id, -32602, "unknown tool")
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
            result = {"content": [{"type": "text", "text": "Notification delivered"}]}
        else:
            return self._error(request_id, -32601, "method not found")
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    @staticmethod
    def _error(request_id: Any, code: int, message: str) -> dict[str, Any]:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": code, "message": message},
        }
