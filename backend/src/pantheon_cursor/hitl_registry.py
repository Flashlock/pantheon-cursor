from __future__ import annotations

import asyncio
from typing import Any


class HitlRegistry:
    def __init__(self) -> None:
        self._waiters: dict[str, asyncio.Future[Any]] = {}
        self._pending: dict[str, dict[str, Any]] = {}

    def register(
        self,
        breakpoint_id: str,
        metadata: dict[str, Any] | None = None,
    ) -> asyncio.Future[Any]:
        future: asyncio.Future[Any] = asyncio.get_running_loop().create_future()
        self._waiters[breakpoint_id] = future
        if metadata is not None:
            self._pending[breakpoint_id] = metadata
        return future

    def resolve(self, breakpoint_id: str, resolution: Any) -> bool:
        future = self._waiters.pop(breakpoint_id, None)
        self._pending.pop(breakpoint_id, None)
        if future is None or future.done():
            return False
        future.set_result(resolution)
        return True

    def discard(self, breakpoint_id: str) -> None:
        self._waiters.pop(breakpoint_id, None)
        self._pending.pop(breakpoint_id, None)

    def pending(self) -> list[dict[str, Any]]:
        return [
            self._pending[breakpoint_id]
            for breakpoint_id in self._waiters
            if breakpoint_id in self._pending
        ]

    def pending_for_chat(
        self,
        chat_id: str,
        session_id: str | None = None,
    ) -> list[dict[str, Any]]:
        matches: list[dict[str, Any]] = []
        for item in self.pending():
            item_chat = item.get("chatId")
            item_session = item.get("sessionId")
            if item_chat is not None and str(item_chat) == chat_id:
                matches.append(item)
                continue
            if session_id and item_session is not None and str(item_session) == session_id:
                matches.append(item)
        return matches
