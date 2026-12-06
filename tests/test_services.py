"""Tests for integration services."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from custom_components.homeconnect_ws.const import DOMAIN
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeconnect_websocket.errors import CodeResponsError
from homeconnect_websocket.message import Action, Message

from . import setup_config_entry
from .const import CONFIG_ENTRIES

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeconnect_websocket.testutils import MockAppliance


async def _setup_device(hass: HomeAssistant) -> str:
    config_entry = CONFIG_ENTRIES[0]
    assert await setup_config_entry(hass, config_entry)
    device_registry = dr.async_get(hass)
    devices = dr.async_entries_for_config_entry(device_registry, config_entry.entry_id)
    return devices[0].id


async def test_start_program_named_with_options(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
) -> None:
    """Test starting a named program sends only the given options."""
    device_id = await _setup_device(hass)

    await hass.services.async_call(
        DOMAIN,
        "start_program",
        {
            "device_id": device_id,
            "program": "Test.Program.Program3",
            "options": {"Test.Option1": 3},
        },
        blocking=True,
    )

    mock_appliance.session.send_sync.assert_awaited_once_with(
        Message(
            resource="/ro/activeProgram",
            action=Action.POST,
            data={"program": 502, "options": [{"uid": 401, "value": 3}]},
        )
    )


async def test_start_program_named_without_options(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
) -> None:
    """Test starting a named program without options sends no option values."""
    device_id = await _setup_device(hass)

    await hass.services.async_call(
        DOMAIN,
        "start_program",
        {"device_id": device_id, "program": "Test.Program.Program1"},
        blocking=True,
    )

    mock_appliance.session.send_sync.assert_awaited_once_with(
        Message(
            resource="/ro/activeProgram",
            action=Action.POST,
            data={"program": 500, "options": []},
        )
    )


async def test_start_program_selected_program(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
) -> None:
    """Test starting without a program starts the selected Program with its option set."""
    device_id = await _setup_device(hass)
    await mock_appliance.entities["Test.SelectedProgram"].update({"value": 500})
    await mock_appliance.entities["Test.Option1"].update({"value": 7})

    await hass.services.async_call(
        DOMAIN,
        "start_program",
        {"device_id": device_id},
        blocking=True,
    )

    mock_appliance.session.send_sync.assert_awaited_once()
    message = mock_appliance.session.send_sync.await_args_list[0].args[0]
    assert message.resource == "/ro/activeProgram"
    assert message.data["program"] == 500
    # unlike a named Program, the selected Program is started with its whole option set,
    # as fullOptionSet is not set to false on the roots of this test Appliance
    assert {"uid": 401, "value": 7} in message.data["options"]
    assert {option["uid"] for option in message.data["options"]} == {401, 402}


async def test_start_program_select_only(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
) -> None:
    """Test selecting a named program writes to SelectedProgram instead of starting it."""
    device_id = await _setup_device(hass)

    await hass.services.async_call(
        DOMAIN,
        "start_program",
        {
            "device_id": device_id,
            "program": "Test.Program.Program1",
            "options": {"Test.Option1": 3},
            "select_only": True,
        },
        blocking=True,
    )

    mock_appliance.session.send_sync.assert_awaited_once()
    message = mock_appliance.session.send_sync.await_args_list[0].args[0]
    assert message.resource == "/ro/selectedProgram"
    assert message.data["program"] == 500
    # which options are sent along a select depends on the fullOptionSet flag of the
    # SelectedProgram root, so only the given option is checked here
    assert {"uid": 401, "value": 3} in message.data["options"]


async def test_start_program_select_only_without_program(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
) -> None:
    """Test select only without a program raises."""
    device_id = await _setup_device(hass)

    with pytest.raises(ServiceValidationError) as exc_info:
        await hass.services.async_call(
            DOMAIN,
            "start_program",
            {"device_id": device_id, "select_only": True},
            blocking=True,
        )
    assert exc_info.value.translation_key == "select_only_without_program"
    mock_appliance.session.send_sync.assert_not_awaited()


async def test_start_program_unknown_program(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
) -> None:
    """Test starting an unknown program raises."""
    device_id = await _setup_device(hass)

    with pytest.raises(ServiceValidationError) as exc_info:
        await hass.services.async_call(
            DOMAIN,
            "start_program",
            {"device_id": device_id, "program": "Test.Program.Unknown"},
            blocking=True,
        )
    assert exc_info.value.translation_key == "program_not_available"
    mock_appliance.session.send_sync.assert_not_awaited()


async def test_start_program_unknown_option(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
) -> None:
    """Test passing an unknown option raises."""
    device_id = await _setup_device(hass)

    with pytest.raises(ServiceValidationError) as exc_info:
        await hass.services.async_call(
            DOMAIN,
            "start_program",
            {
                "device_id": device_id,
                "program": "Test.Program.Program1",
                "options": {"Test.Option.Unknown": 1},
            },
            blocking=True,
        )
    assert exc_info.value.translation_key == "option_not_available"
    mock_appliance.session.send_sync.assert_not_awaited()


async def test_start_program_no_program_selected(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
) -> None:
    """Test starting without a program while nothing is selected raises."""
    device_id = await _setup_device(hass)

    with pytest.raises(ServiceValidationError) as exc_info:
        await hass.services.async_call(
            DOMAIN,
            "start_program",
            {"device_id": device_id},
            blocking=True,
        )
    assert exc_info.value.translation_key == "no_program_selected"
    mock_appliance.session.send_sync.assert_not_awaited()


async def test_start_program_appliance_error(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
) -> None:
    """Test an error response to a Program start is reported."""
    device_id = await _setup_device(hass)
    mock_appliance.session.send_sync.side_effect = CodeResponsError(512, "/ro/activeProgram")

    with pytest.raises(ServiceValidationError) as exc_info:
        await hass.services.async_call(
            DOMAIN,
            "start_program",
            {"device_id": device_id, "program": "Test.Program.Program1"},
            blocking=True,
        )
    assert exc_info.value.translation_key == "start_program_error"
    assert exc_info.value.translation_placeholders == {
        "code": 512,
        "resource": "/ro/activeProgram",
    }


async def test_start_program_select_only_appliance_error(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
) -> None:
    """Test an error response to a Program select is reported."""
    device_id = await _setup_device(hass)
    mock_appliance.session.send_sync.side_effect = CodeResponsError(510, "/ro/selectedProgram")

    with pytest.raises(ServiceValidationError) as exc_info:
        await hass.services.async_call(
            DOMAIN,
            "start_program",
            {
                "device_id": device_id,
                "program": "Test.Program.Program1",
                "select_only": True,
            },
            blocking=True,
        )
    assert exc_info.value.translation_key == "start_program_error"
    assert exc_info.value.translation_placeholders == {
        "code": 510,
        "resource": "/ro/selectedProgram",
    }
