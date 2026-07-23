from __future__ import annotations

import asyncio
import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


class CorruptSessionIndex(RuntimeError):
    pass


@dataclass(slots=True)
class SessionRecord:
    session_id: str
    chat_id: str
    title: str
    order: int
    workspace: str
    updated_at: str
    latest_plan: dict[str, Any] | None = None
    latest_todos: list[dict[str, Any]] | None = None

    @classmethod
    def parse(cls, value: object) -> "SessionRecord":
        if not isinstance(value, dict):
            raise ValueError("record is not an object")
        required = ("sessionId", "chatId", "title", "order", "workspace", "updatedAt")
        if any(key not in value for key in required):
            raise ValueError("record is missing fields")
        return cls(
            session_id=str(value["sessionId"]),
            chat_id=str(value["chatId"]),
            title=str(value["title"]),
            order=int(value["order"]),
            workspace=str(value["workspace"]),
            updated_at=str(value["updatedAt"]),
            latest_plan=value.get("latestPlan"),
            latest_todos=value.get("latestTodos"),
        )

    def json(self) -> dict[str, Any]:
        raw = asdict(self)
        return {
            "sessionId": raw["session_id"],
            "chatId": raw["chat_id"],
            "title": raw["title"],
            "order": raw["order"],
            "workspace": raw["workspace"],
            "updatedAt": raw["updated_at"],
            **({"latestPlan": self.latest_plan} if self.latest_plan is not None else {}),
            **({"latestTodos": self.latest_todos} if self.latest_todos is not None else {}),
        }


class SessionIndex:
    def __init__(self, data_dir: Path):
        self.path = data_dir / "cursor-sessions.json"
        self._lock = asyncio.Lock()
        self._records: dict[str, SessionRecord] | None = None

    def _read_sync(self) -> dict[str, SessionRecord]:
        if not self.path.exists():
            return {}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict) or raw.get("version") != 1:
                raise ValueError("unsupported index schema")
            records = [SessionRecord.parse(item) for item in raw.get("sessions", [])]
            if len({item.chat_id for item in records}) != len(records):
                raise ValueError("duplicate chat id")
            return {item.chat_id: item for item in records}
        except (OSError, UnicodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
            raise CorruptSessionIndex(f"session index is corrupt: {exc}") from exc

    async def load(self) -> None:
        async with self._lock:
            self._records = await asyncio.to_thread(self._read_sync)

    def _ready(self) -> dict[str, SessionRecord]:
        if self._records is None:
            raise RuntimeError("session index not loaded")
        return self._records

    async def list(self) -> list[SessionRecord]:
        async with self._lock:
            return sorted(
                self._ready().values(),
                key=lambda item: (item.updated_at, item.order),
                reverse=True,
            )

    async def get(self, chat_id: str) -> SessionRecord | None:
        async with self._lock:
            return self._ready().get(chat_id)

    async def get_by_session(self, session_id: str) -> SessionRecord | None:
        async with self._lock:
            for record in self._ready().values():
                if record.session_id == session_id:
                    return record
            return None

    async def put(self, record: SessionRecord) -> None:
        async with self._lock:
            self._ready()[record.chat_id] = record
            await asyncio.to_thread(self._write_sync)

    async def delete(self, chat_id: str) -> bool:
        async with self._lock:
            existed = self._ready().pop(chat_id, None) is not None
            if existed:
                await asyncio.to_thread(self._write_sync)
            return existed

    def _write_sync(self) -> None:
        payload = {
            "version": 1,
            "sessions": [item.json() for item in self._ready().values()],
        }
        temporary = self.path.with_suffix(f".tmp-{os.getpid()}")
        try:
            with temporary.open("w", encoding="utf-8", newline="\n") as handle:
                json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self.path)
        finally:
            temporary.unlink(missing_ok=True)
