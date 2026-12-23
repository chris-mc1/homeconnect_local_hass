"""Helper functions."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

import pytest
from custom_components.homeconnect_ws.helpers import (
    EntityMatch,
    error_decorator,
    get_entities_from_regex,
    get_groups_from_regex,
    start_program,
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


@pytest.mark.parametrize(
    ("update", "sent"),
    [
        ({"value": 160}, True),
        ({"value": 0}, False),
        ({"value": 300}, False),
        ({"value": 160, "available": False}, False),
        ({"value": 160, "access": "read"}, False),
        ({}, False),
    ],
)
async def test_start_program_options(
    mock_homeconnect_appliance: MockApplianceType,
    update: dict[str, Any],
    sent: bool,  # noqa: FBT001
) -> None:
    """Test only options the appliance can accept are sent when starting a program."""
    appliance = await mock_homeconnect_appliance(description=DEVICE_DESCRIPTION)
    await appliance.entities["Test.Option1"].update({"min": 30, "max": 275, **update})

    await start_program(appliance, appliance.programs["Test.Program.Program1"])

    message = appliance.session.send_sync.await_args.args[0]
    assert message.resource == "/ro/activeProgram"
    assert message.data == {
        "program": 500,
        "options": [{"uid": 401, "value": 160}] if sent else [],
    }
