from __future__ import annotations

import asyncio
import json

import pytest

from pantheon_cursor.acp.rpc import JsonRpc


class FakeWriter:
    def __init__(self):
        self.lines: list[bytes] = []

    def write(self, data: bytes) -> None:
        self.lines.append(data)

    async def drain(self) -> None:
        pass

    def close(self) -> None:
        pass

    async def wait_closed(self) -> None:
        pass


@pytest.mark.asyncio
async def test_routes_out_of_order_responses_and_notifications():
    reader = asyncio.StreamReader()
    writer = FakeWriter()
    notifications = []

    async def on_request(method, params):
        return {"handled": method, **params}

    async def on_notification(method, params):
        notifications.append((method, params))

    rpc = JsonRpc(reader, writer, on_request, on_notification)  # type: ignore[arg-type]
    rpc.start()
    first = asyncio.create_task(rpc.request("first"))
    second = asyncio.create_task(rpc.request("second"))
    await asyncio.sleep(0)
    sent = [json.loads(line) for line in writer.lines]
    reader.feed_data(
        json.dumps({"jsonrpc": "2.0", "id": sent[1]["id"], "result": 2}).encode() + b"\n"
    )
    reader.feed_data(
        json.dumps({"jsonrpc": "2.0", "method": "unknown/update", "params": {"x": 1}}).encode()
        + b"\n"
    )
    reader.feed_data(
        json.dumps({"jsonrpc": "2.0", "id": sent[0]["id"], "result": 1}).encode() + b"\n"
    )
    assert await first == 1
    assert await second == 2
    await asyncio.sleep(0)
    assert notifications == [("unknown/update", {"x": 1})]
    await rpc.close()


@pytest.mark.asyncio
async def test_answers_server_requests():
    reader = asyncio.StreamReader()
    writer = FakeWriter()

    async def on_request(method, params):
        return {"choice": params["id"]}

    async def on_notification(method, params):
        pass

    rpc = JsonRpc(reader, writer, on_request, on_notification)  # type: ignore[arg-type]
    rpc.start()
    reader.feed_data(
        b'{"jsonrpc":"2.0","id":99,"method":"cursor/ask_question","params":{"id":"q1"}}\n'
    )
    await asyncio.sleep(0.01)
    assert json.loads(writer.lines[-1]) == {
        "jsonrpc": "2.0",
        "id": 99,
        "result": {"choice": "q1"},
    }
    await rpc.close()
