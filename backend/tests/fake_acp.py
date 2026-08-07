from __future__ import annotations

import json
import sys
import uuid


_SESSIONS: dict[str, list[dict[str, str]]] = {}


def _emit_history(session_id: str) -> None:
    history = _SESSIONS.get(session_id) or [
        {"role": "user", "text": "loaded history"},
    ]
    for item in history:
        kind = "user_message_chunk" if item["role"] == "user" else "agent_message_chunk"
        print(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "method": "session/update",
                    "params": {
                        "sessionId": session_id,
                        "update": {
                            "sessionUpdate": kind,
                            "content": {"type": "text", "text": item["text"]},
                        },
                    },
                }
            ),
            flush=True,
        )


for line in sys.stdin:
    message = json.loads(line)
    if "id" not in message:
        continue
    method = message.get("method")
    if method == "initialize":
        result = {
            "protocolVersion": 1,
            "agentCapabilities": {
                "loadSession": True,
                "mcpCapabilities": {"http": True},
                "sessionCapabilities": {"list": {}},
            },
            "authMethods": [],
        }
    elif method == "session/new":
        assert isinstance(message["params"]["cwd"], str)
        assert isinstance(message["params"]["mcpServers"], list)
        session_id = f"session-{uuid.uuid4()}"
        _SESSIONS[session_id] = []
        modes = [
            {"value": "agent", "name": "Agent"},
            {"value": "plan", "name": "Plan"},
            {"value": "ask", "name": "Ask"},
        ]
        result = {
            "sessionId": session_id,
            "configOptions": [
                {
                    "id": "mode",
                    "category": "mode",
                    "currentValue": "agent",
                    "options": modes,
                },
                {
                    "id": "model",
                    "category": "model",
                    "currentValue": "auto",
                    "options": [{"value": "auto", "name": "Auto"}],
                },
            ],
            "modes": {
                "currentModeId": "agent",
                "availableModes": [
                    {"id": "agent", "name": "Agent"},
                    {"id": "plan", "name": "Plan"},
                    {"id": "ask", "name": "Ask"},
                ],
            },
        }
    elif method == "session/load":
        assert set(message["params"]) >= {"sessionId", "cwd", "mcpServers"}
        session_id = message["params"]["sessionId"]
        # Always replay history (including when the session is already active).
        _emit_history(session_id)
        result = None
    elif method == "session/list":
        result = {"sessions": []}
    elif method == "session/prompt":
        session_id = message["params"]["sessionId"]
        prompt = message["params"].get("prompt") or []
        user_text = ""
        if isinstance(prompt, list) and prompt:
            first = prompt[0]
            if isinstance(first, dict):
                user_text = str(first.get("text") or "")
        if user_text:
            _SESSIONS.setdefault(session_id, []).append({"role": "user", "text": user_text})
        agent_text = "ok"
        _SESSIONS.setdefault(session_id, []).append({"role": "assistant", "text": agent_text})
        print(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "method": "session/update",
                    "params": {
                        "sessionId": session_id,
                        "update": {
                            "sessionUpdate": "agent_message_chunk",
                            "content": {"type": "text", "text": agent_text},
                        },
                    },
                }
            ),
            flush=True,
        )
        result = {"stopReason": "end_turn"}
    elif method == "session/set_mode":
        session_id = message["params"]["sessionId"]
        mode_id = message["params"]["modeId"]
        # Sparse result on purpose — empty configOptions must not wipe the cache.
        print(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "method": "session/update",
                    "params": {
                        "sessionId": session_id,
                        "update": {
                            "sessionUpdate": "current_mode_update",
                            "currentModeId": mode_id,
                        },
                    },
                }
            ),
            flush=True,
        )
        result = {"sessionId": session_id, "configOptions": []}
    elif method == "session/set_config_option":
        session_id = message["params"]["sessionId"]
        config_id = message["params"]["configId"]
        value = message["params"]["value"]
        result = {
            "sessionId": session_id,
            "configOptions": [
                {
                    "id": config_id,
                    "category": "mode" if config_id == "mode" else "model",
                    "currentValue": value,
                    "options": [{"value": value, "name": str(value)}],
                }
            ],
        }
    else:
        result = {}
    print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}), flush=True)
