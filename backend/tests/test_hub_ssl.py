from __future__ import annotations

from pathlib import Path

import certifi
import pytest

from pantheon_cursor.hub import HubClient


def test_certifi_bundle_exists() -> None:
    path = Path(certifi.where())
    assert path.is_file()


@pytest.mark.asyncio
async def test_hub_client_constructs_with_certifi_verify() -> None:
    hub = HubClient(None, None, "instance")
    try:
        assert hub.client is not None
    finally:
        await hub.close()
