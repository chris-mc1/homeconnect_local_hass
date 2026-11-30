"""Tests for the coordinator connection loop."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, MagicMock

from custom_components.homeconnect_ws import coordinator
from custom_components.homeconnect_ws.const import (
    CONNECT_RETRY_DELAY_MAX,
    CONNECT_RETRY_DELAY_MIN,
)
from homeassistant.const import CONF_HOST
from homeconnect_websocket import ConnectionFailedError

if TYPE_CHECKING:
    import pytest


async def test_connect_retry_backs_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """A connect() that fails immediately must not spin without yielding to the event loop."""
    coord = coordinator.HomeConnectCoordinator.__new__(coordinator.HomeConnectCoordinator)
    coord._connecting = True
    coord.logger = logging.getLogger(__name__)
    coord.config_entry = MagicMock(data={CONF_HOST: "1.2.3.4"})
    coord.appliance = MagicMock()
    coord.appliance.info = {"vib": "test"}
    coord.appliance.connect = AsyncMock(side_effect=ConnectionFailedError())
    coord.appliance.close = AsyncMock()

    attempts = 12
    delays: list[float] = []

    async def fake_sleep(delay: float) -> None:
        delays.append(delay)
        if len(delays) >= attempts:
            coord._connecting = False

    monkeypatch.setattr(coordinator.asyncio, "sleep", fake_sleep)

    await coord._connect()

    assert coord.appliance.connect.await_count == attempts
    assert delays[0] == CONNECT_RETRY_DELAY_MIN
    assert delays[1] == CONNECT_RETRY_DELAY_MIN * 2
    assert max(delays) == CONNECT_RETRY_DELAY_MAX
    assert delays == sorted(delays)
