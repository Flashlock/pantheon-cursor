from __future__ import annotations

import json
import sys
import uuid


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
        result = {
            "sessionId": f"session-{uuid.uuid4()}",
            "configOptions": [],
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
        result = None
    elif method == "session/list":
        result = {"sessions": []}
    elif method == "session/prompt":
        print(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "method": "session/update",
                    "params": {
                        "sessionId": message["params"]["sessionId"],
                        "update": {
                            "sessionUpdate": "agent_message_chunk",
                            "content": {"type": "text", "text": "ok"},
                        },
                    },
                }
            ),
            flush=True,
        )
        result = {"stopReason": "end_turn"}
    else:
        result = {}
    print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}), flush=True)
