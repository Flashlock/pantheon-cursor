from __future__ import annotations

import asyncio
from typing import Any

import certifi
import httpx


class HubError(RuntimeError):
    pass


class HubClient:
    def __init__(self, base_url: str | None, token: str | None, instance_id: str):
        self.base_url = base_url.rstrip("/") if base_url else None
        self.token = token
        self.instance_id = instance_id
        # Explicit CA bundle so frozen PyInstaller builds (esp. Linux) can create
        # an SSL context when system default paths are missing.
        self.client = httpx.AsyncClient(timeout=20, verify=certifi.where())

    async def close(self) -> None:
        await self.client.aclose()

    def _headers(self) -> dict[str, str]:
        return {"X-Pantheon-Instance-Token": self.token} if self.token else {}

    def _request_headers(self, mfe_session: str | None = None) -> dict[str, str]:
        headers = self._headers()
        if mfe_session:
            headers["X-Pantheon-Mfe-Session"] = mfe_session
        return headers

    async def create_interrupt(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.base_url:
            raise HubError("HITL hub is not configured")
        response = await self.client.post(
            f"{self.base_url}/api/v1/hitl/interrupt", json=payload, headers=self._headers()
        )
        if response.status_code >= 400:
            raise HubError(f"hub interrupt failed ({response.status_code})")
        return response.json()

    async def active(self, mfe_session: str | None = None) -> list[dict[str, Any]]:
        if not self.base_url:
            return []
        response = await self.client.get(
            f"{self.base_url}/api/v1/instances/{self.instance_id}/hitl/active",
            headers=self._request_headers(mfe_session),
        )
        response.raise_for_status()
        value = response.json()
        return value if isinstance(value, list) else value.get("requests", value.get("items", []))

    async def resolve(
        self, interrupt_id: str, answer: Any, mfe_session: str | None = None
    ) -> dict[str, Any]:
        if not self.base_url:
            raise HubError("HITL hub is not configured")
        response = await self.client.post(
            f"{self.base_url}/api/v1/instances/{self.instance_id}/hitl/{interrupt_id}/resolve",
            json={"resolution": answer},
            headers=self._request_headers(mfe_session),
        )
        if response.status_code >= 400:
            raise HubError(f"hub resolve failed ({response.status_code})")
        return response.json()

    async def notify(self, message: str) -> None:
        if not self.base_url:
            raise HubError("Pantheon Hub is not configured")
        response = await self.client.post(
            f"{self.base_url}/api/v1/instances/{self.instance_id}/message",
            json={"message": message},
            headers=self._headers(),
        )
        if response.status_code >= 400:
            raise HubError(f"hub notification failed ({response.status_code})")

    async def wait(self, interrupt_id: str) -> Any:
        if not self.base_url:
            raise HubError("HITL hub is not configured")
        while True:
            response = await self.client.get(
                f"{self.base_url}/api/v1/hitl/{interrupt_id}/status", headers=self._headers()
            )
            if response.status_code >= 400:
                raise HubError(f"hub poll failed ({response.status_code})")
            value = response.json()
            if value.get("status") in {"RESOLVED", "ABORTED"}:
                if value["status"] == "ABORTED":
                    raise HubError("HITL request was aborted")
                return value.get("resolution")
            await asyncio.sleep(1)
