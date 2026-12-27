"""Helper functions."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import pytest
from custom_components.homeconnect_ws.helpers import (
    EntityMatch,
    error_decorator,
    get_entities_from_regex,
    get_groups_from_regex,
)
from homeassistant.exceptions import HomeAssistantError
from homeconnect_websocket.errors import (
    AccessError,
    CodeResponsError,
    HCConnectionError,
    NotConnectedError,
)

from .const import DEVICE_DESCRIPTION

if TYPE_CHECKING:
    from homeconnect_websocket.testutils import MockApplianceType


async def test_get_entities_from_regex(mock_homeconnect_appliance: MockApplianceType) -> None:
    """Test get_entities_from_regex helper."""
    appliance = await mock_homeconnect_appliance(description=DEVICE_DESCRIPTION)
    pattern = re.compile(r"^Test\.RegEx\.(.*)\..*$")
    result = get_entities_from_regex(appliance, pattern)
    assert result == [
        EntityMatch(entity="Test.RegEx.001.Sensor", groups=("001",)),
        EntityMatch(entity="Test.RegEx.002.Sensor", groups=("002",)),
        EntityMatch(entity="Test.RegEx.001.Switch", groups=("001",)),
        EntityMatch(entity="Test.RegEx.002.Switch", groups=("002",)),
    ]


async def test_get_groups_from_regex(mock_homeconnect_appliance: MockApplianceType) -> None:
    """Test get_groups_from_regex helper."""
    appliance = await mock_homeconnect_appliance(description=DEVICE_DESCRIPTION)
    pattern = re.compile(r"^Test\.RegEx\.(.*)\..*$")
    result = get_groups_from_regex(appliance, pattern)
    assert result == {("001",), ("002",)}


@pytest.mark.parametrize(
    ("error", "translation_key", "translation_placeholders"),
    [
        (AccessError, "access_error", None),
        (
            CodeResponsError(code=400, resource="/ro/values"),
            "code_respons",
            {"message": "400 BadRequest"},
        ),
        (NotConnectedError, "not_connected", None),
        (HCConnectionError, "connection_error", None),
        (TimeoutError, "timeout_error", None),
    ],
)
async def test_error_decorator(
    error: Exception, translation_key: str, translation_placeholders: dict[str, str] | None
) -> None:
    """Test @error_decorator."""

    @error_decorator
    async def raises() -> None:
        raise error

    with pytest.raises(HomeAssistantError) as excinfo:
        await raises()

    assert translation_key == excinfo.value.translation_key
    assert translation_placeholders == excinfo.value.translation_placeholders
