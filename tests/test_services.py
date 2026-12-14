"""Tests for services."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from custom_components.homeconnect_ws.const import DOMAIN
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeconnect_websocket.message import Action, Message

from . import setup_config_entry
from .const import CONFIG_ENTRIES

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeconnect_websocket.testutils import MockAppliance


def _get_device_id(hass: HomeAssistant) -> str:
    device_registry = dr.async_get(hass)
    devices = dr.async_entries_for_config_entry(device_registry, CONFIG_ENTRIES[0].entry_id)
    assert len(devices) == 1
    return devices[0].id


def _start_message(program_uid: int, options: list[dict]) -> Message:
    return Message(
        resource="/ro/activeProgram",
        action=Action.POST,
        data={"program": program_uid, "options": options},
    )


async def test_start_program_selected(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
) -> None:
    """Test starting the selected Program."""
    assert await setup_config_entry(hass, CONFIG_ENTRIES[0])
    await mock_appliance.entities["Test.SelectedProgram"].update({"value": 500})
    await hass.async_block_till_done()

    await hass.services.async_call(
        DOMAIN,
        "start_program",
        {"device_id": _get_device_id(hass)},
        blocking=True,
    )

    mock_appliance.session.send_sync.assert_awaited_once_with(
        _start_message(500, [{"uid": 401, "value": None}, {"uid": 402, "value": None}])
    )


async def test_start_program_no_program_selected(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
) -> None:
    """Test starting without a selected Program and without 'program'."""
    assert await setup_config_entry(hass, CONFIG_ENTRIES[0])

    with pytest.raises(ServiceValidationError) as exc_info:
        await hass.services.async_call(
            DOMAIN,
            "start_program",
            {"device_id": _get_device_id(hass)},
            blocking=True,
        )
    assert exc_info.value.translation_key == "no_program_selected"
    mock_appliance.session.send_sync.assert_not_awaited()


@pytest.mark.parametrize(
    ("program", "program_uid"),
    [
        ("Test.Program.Program2", 501),
        ("test_program_program1", 500),
    ],
)
async def test_start_program_directly(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
    program: str,
    program_uid: int,
) -> None:
    """Test starting a Program by key or select name, without a selected Program."""
    assert await setup_config_entry(hass, CONFIG_ENTRIES[0])

    await hass.services.async_call(
        DOMAIN,
        "start_program",
        {"device_id": _get_device_id(hass), "program": program},
        blocking=True,
    )

    mock_appliance.session.send_sync.assert_awaited_once_with(
        _start_message(program_uid, [{"uid": 401, "value": None}, {"uid": 402, "value": None}])
    )


async def test_start_program_directly_over_selected(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
) -> None:
    """Test 'program' takes precedence over the selected Program."""
    assert await setup_config_entry(hass, CONFIG_ENTRIES[0])
    await mock_appliance.entities["Test.SelectedProgram"].update({"value": 500})
    await hass.async_block_till_done()

    await hass.services.async_call(
        DOMAIN,
        "start_program",
        {"device_id": _get_device_id(hass), "program": "Test.Program.Program2"},
        blocking=True,
    )

    mock_appliance.session.send_sync.assert_awaited_once_with(
        _start_message(501, [{"uid": 401, "value": None}, {"uid": 402, "value": None}])
    )


async def test_start_program_with_options(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
) -> None:
    """Test starting a Program with options."""
    assert await setup_config_entry(hass, CONFIG_ENTRIES[0])

    await hass.services.async_call(
        DOMAIN,
        "start_program",
        {
            "device_id": _get_device_id(hass),
            "program": "Test.Program.Program1",
            "options": {"Test.Option1": 180},
        },
        blocking=True,
    )

    mock_appliance.session.send_sync.assert_awaited_once_with(
        _start_message(500, [{"uid": 401, "value": 180}, {"uid": 402, "value": None}])
    )


async def test_start_program_unknown_program(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
) -> None:
    """Test starting an unknown Program."""
    assert await setup_config_entry(hass, CONFIG_ENTRIES[0])

    with pytest.raises(ServiceValidationError) as exc_info:
        await hass.services.async_call(
            DOMAIN,
            "start_program",
            {"device_id": _get_device_id(hass), "program": "Test.Program.Unknown"},
            blocking=True,
        )
    assert exc_info.value.translation_key == "program_not_available"
    mock_appliance.session.send_sync.assert_not_awaited()


async def test_start_program_unknown_option(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
) -> None:
    """Test starting a Program with an unknown option."""
    assert await setup_config_entry(hass, CONFIG_ENTRIES[0])

    with pytest.raises(ServiceValidationError) as exc_info:
        await hass.services.async_call(
            DOMAIN,
            "start_program",
            {
                "device_id": _get_device_id(hass),
                "program": "Test.Program.Program1",
                "options": {"Test.Unknown": 1},
            },
            blocking=True,
        )
    assert exc_info.value.translation_key == "option_not_available"
    mock_appliance.session.send_sync.assert_not_awaited()
