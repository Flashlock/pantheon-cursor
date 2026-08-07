from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from pantheon_cursor import MAX_NDJSON_BYTES

# REMOVEME: see pantheon_cursor.acp_debug module docstring
from pantheon_cursor.acp_debug import acp_debug

log = logging.getLogger(__name__)
RequestHandler = Callable[[str, dict[str, Any]], Awaitable[Any]]
NotificationHandler = Callable[[str, dict[str, Any]], Awaitable[None]]


class RpcError(RuntimeError):
    def __init__(self, message: str, code: int | None = None, data: Any = None):
        detail = data.get("message") if isinstance(data, dict) else None
        super().__init__(f"{message}: {detail}" if detail else message)
        self.code = code
        self.data = data


DisconnectHandler = Callable[[BaseException], None]


class JsonRpc:
    def __init__(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        on_request: RequestHandler,
        on_notification: NotificationHandler,
        on_disconnect: DisconnectHandler | None = None,
    ):
        self.reader = reader
        self.writer = writer
        self.on_request = on_request
        self.on_notification = on_notification
        self.on_disconnect = on_disconnect
        self._next_id = 1
        self._pending: dict[int, asyncio.Future[Any]] = {}
        self._write_lock = asyncio.Lock()
        self._reader_task: asyncio.Task[None] | None = None
        self._intentional_close = False

    def start(self) -> None:
        if self._reader_task is not None:
            raise RuntimeError("JSON-RPC reader already started")
        self._reader_task = asyncio.create_task(self._read_loop(), name="acp-jsonrpc-reader")

    async def close(self) -> None:
        self._intentional_close = True
        if self._reader_task:
            self._reader_task.cancel()
            await asyncio.gather(self._reader_task, return_exceptions=True)
            self._reader_task = None
        with contextlib.suppress(Exception):
            self.writer.close()
            await self.writer.wait_closed()
        self._fail_pending(RpcError("ACP transport closed"))

    async def _send(self, message: dict[str, Any]) -> None:
        encoded = json.dumps(message, separators=(",", ":")).encode() + b"\n"
        if len(encoded) > MAX_NDJSON_BYTES:
            raise RpcError("JSON-RPC message exceeds size limit")
        async with self._write_lock:
            self.writer.write(encoded)
            await self.writer.drain()

    async def request(self, method: str, params: dict[str, Any] | None = None) -> Any:
        request_id = self._next_id
        self._next_id += 1
        future = asyncio.get_running_loop().create_future()
        self._pending[request_id] = future
        try:
            await self._send(
                {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}}
            )
            return await future
        finally:
            self._pending.pop(request_id, None)

    async def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        await self._send({"jsonrpc": "2.0", "method": method, "params": params or {}})

    async def _read_loop(self) -> None:
        try:
            while True:
                line = await self.reader.readline()
                if not line:
                    raise RpcError("ACP process closed stdout")
                if len(line) > MAX_NDJSON_BYTES:
                    raise RpcError("ACP message exceeds size limit")
                try:
                    message = json.loads(line)
                except json.JSONDecodeError:
                    log.error("Ignoring invalid ACP JSON")
                    # REMOVEME: see pantheon_cursor.acp_debug module docstring
                    acp_debug("acp.transport", reason="invalid_json")
                    continue
                if not isinstance(message, dict):
                    continue
                if "method" in message and "id" in message:
                    # Client requests (HITL) can block for a long time; do not stall the reader.
                    asyncio.create_task(self._handle_request(message))
                elif "method" in message:
                    # Await notifications so session/load history is in the retained
                    # buffer before the matching RPC response completes.
                    try:
                        await self.on_notification(
                            str(message["method"]), message.get("params") or {}
                        )
                    except Exception:
                        log.exception("ACP notification handler failed")
                elif "id" in message:
                    future = self._pending.get(message["id"])
                    if future and not future.done():
                        if "error" in message:
                            error = message["error"]
                            future.set_exception(
                                RpcError(
                                    str(error.get("message", "ACP error")),
                                    error.get("code"),
                                    error.get("data"),
                                )
                            )
                        else:
                            future.set_result(message.get("result"))
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.error("ACP reader stopped: %s", exc)
            # REMOVEME: see pantheon_cursor.acp_debug module docstring
            acp_debug("acp.transport", reason="reader_stopped", error=type(exc).__name__)
            self._fail_pending(exc)
            if not self._intentional_close and self.on_disconnect is not None:
                with contextlib.suppress(Exception):
                    self.on_disconnect(exc)

    async def _handle_request(self, message: dict[str, Any]) -> None:
        request_id = message["id"]
        try:
            result = await self.on_request(str(message["method"]), message.get("params") or {})
            await self._send({"jsonrpc": "2.0", "id": request_id, "result": result})
        except Exception as exc:
            log.exception("ACP request handler failed")
            await self._send(
                {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "error": {"code": -32000, "message": str(exc)},
                }
            )

    def _fail_pending(self, exc: BaseException) -> None:
        for future in self._pending.values():
            if not future.done():
                future.set_exception(exc)
