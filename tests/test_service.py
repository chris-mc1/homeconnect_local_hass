"""Test the Nina services."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from custom_components.homeconnect_ws.const import (
    DOMAIN,
    SERVICE_ACKNOWLEDGE_EVENT,
    SERVICE_REJECT_EVENT,
    SERVICE_SET_FINISH_IN,
    SERVICE_SET_START_IN,
    SERVICE_START_PROGRAM,
)
from homeassistant.const import ATTR_DEVICE_ID
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeconnect_websocket import CodeResponsError
from homeconnect_websocket.message import Action, Message

from . import setup_config_entry
from .const import CONFIG_ENTRIES, MOCK_AES_DEVICE_ID

if TYPE_CHECKING:
    from unittest.mock import Mock

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.device_registry import DeviceRegistry
    from homeconnect_websocket.testutils import MockAppliance


async def test_service_registration(
    hass: HomeAssistant,
    patch_create_appliance: Mock,
) -> None:
    """Test servicess registration."""
    assert await setup_config_entry(hass, CONFIG_ENTRIES[0])

    services = hass.services.async_services_for_domain(DOMAIN)

    assert len(services) == 5
    assert SERVICE_START_PROGRAM in services
    assert SERVICE_SET_START_IN in services
    assert SERVICE_SET_FINISH_IN in services
    assert SERVICE_ACKNOWLEDGE_EVENT in services
    assert SERVICE_REJECT_EVENT in services


async def test_start_program(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    device_registry: DeviceRegistry,
) -> None:
    """Test start_program service."""
    await mock_appliance.entities["Test.SelectedProgram"].update({"value": 500})
    config_entry = await setup_config_entry(hass, CONFIG_ENTRIES[0])
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, MOCK_AES_DEVICE_ID), config_entry.entry_id
    )

    await hass.services.async_call(
        DOMAIN,
        SERVICE_START_PROGRAM,
        {
            ATTR_DEVICE_ID: device.id,
            "start_in": {"hours": 1, "minutes": 10, "seconds": 15},
            "finish_in": {"hours": 1, "minutes": 10, "seconds": 15},
        },
        blocking=True,
    )
    mock_appliance.session.send_sync.assert_awaited_once_with(
        Message(
            resource="/ro/activeProgram",
            action=Action.POST,
            data={
                "program": 500,
                "options": [
                    {"uid": 405, "value": 4215},
                    {"uid": 406, "value": 4215},
                    {"uid": 401, "value": None},
                    {"uid": 402, "value": None},
                ],
            },
        )
    )


def _start_message(program_uid: int, options: list[dict]) -> Message:
    return Message(
        resource="/ro/activeProgram",
        action=Action.POST,
        data={"program": program_uid, "options": options},
    )


async def test_start_program_no_program_selected(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
) -> None:
    """Test starting without a selected Program and without 'program'."""
    config_entry = await setup_config_entry(hass, CONFIG_ENTRIES[0])

    with pytest.raises(ServiceValidationError) as exc_info:
        await hass.services.async_call(
            DOMAIN,
            SERVICE_START_PROGRAM,
            {ATTR_DEVICE_ID: config_entry.entry_id},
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
    program: str,
    program_uid: int,
) -> None:
    """Test starting a Program by key or select name, without a selected Program."""
    config_entry = await setup_config_entry(hass, CONFIG_ENTRIES[0])

    await hass.services.async_call(
        DOMAIN,
        SERVICE_START_PROGRAM,
        {ATTR_DEVICE_ID: config_entry.entry_id, "program": program},
        blocking=True,
    )

    mock_appliance.session.send_sync.assert_awaited_once_with(
        _start_message(program_uid, [{"uid": 401, "value": None}, {"uid": 402, "value": None}])
    )


async def test_start_program_directly_over_selected(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
) -> None:
    """Test 'program' takes precedence over the selected Program."""
    config_entry = await setup_config_entry(hass, CONFIG_ENTRIES[0])
    await mock_appliance.entities["Test.SelectedProgram"].update({"value": 500})
    await hass.async_block_till_done()

    await hass.services.async_call(
        DOMAIN,
        SERVICE_START_PROGRAM,
        {ATTR_DEVICE_ID: config_entry.entry_id, "program": "Test.Program.Program2"},
        blocking=True,
    )

    mock_appliance.session.send_sync.assert_awaited_once_with(
        _start_message(501, [{"uid": 401, "value": None}, {"uid": 402, "value": None}])
    )


async def test_start_program_with_options(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
) -> None:
    """Test starting a Program with options."""
    config_entry = await setup_config_entry(hass, CONFIG_ENTRIES[0])

    await hass.services.async_call(
        DOMAIN,
        SERVICE_START_PROGRAM,
        {
            ATTR_DEVICE_ID: config_entry.entry_id,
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
) -> None:
    """Test starting an unknown Program."""
    config_entry = await setup_config_entry(hass, CONFIG_ENTRIES[0])

    with pytest.raises(ServiceValidationError) as exc_info:
        await hass.services.async_call(
            DOMAIN,
            SERVICE_START_PROGRAM,
            {ATTR_DEVICE_ID: config_entry.entry_id, "program": "Test.Program.Unknown"},
            blocking=True,
        )
    assert exc_info.value.translation_key == "program_not_available"
    mock_appliance.session.send_sync.assert_not_awaited()


async def test_start_program_unknown_option(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
) -> None:
    """Test starting a Program with an unknown option."""
    config_entry = await setup_config_entry(hass, CONFIG_ENTRIES[0])

    with pytest.raises(ServiceValidationError) as exc_info:
        await hass.services.async_call(
            DOMAIN,
            SERVICE_START_PROGRAM,
            {
                ATTR_DEVICE_ID: config_entry.entry_id,
                "program": "Test.Program.Program1",
                "options": {"Test.Unknown": 1},
            },
            blocking=True,
        )
    assert exc_info.value.translation_key == "option_not_available"
    mock_appliance.session.send_sync.assert_not_awaited()


async def test_set_start_in(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    device_registry: DeviceRegistry,
) -> None:
    """Test set_start_in service."""
    config_entry = await setup_config_entry(hass, CONFIG_ENTRIES[0])
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, MOCK_AES_DEVICE_ID), config_entry.entry_id
    )

    await hass.services.async_call(
        DOMAIN,
        SERVICE_SET_START_IN,
        {
            ATTR_DEVICE_ID: device.id,
            "start_in": {"hours": 1, "minutes": 10, "seconds": 15},
        },
        blocking=True,
    )

    mock_appliance.session.send_sync.assert_awaited_with(
        Message(
            resource="/ro/values",
            action=Action.POST,
            data={"uid": 405, "value": 4215},
        )
    )


async def test_set_finish_in(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    device_registry: DeviceRegistry,
) -> None:
    """Test set_finish_in service."""
    config_entry = await setup_config_entry(hass, CONFIG_ENTRIES[0])
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, MOCK_AES_DEVICE_ID), config_entry.entry_id
    )

    await hass.services.async_call(
        DOMAIN,
        SERVICE_SET_FINISH_IN,
        {
            ATTR_DEVICE_ID: device.id,
            "finish_in": {"hours": 1, "minutes": 10, "seconds": 15},
        },
        blocking=True,
    )
    mock_appliance.session.send_sync.assert_awaited_once_with(
        Message(
            resource="/ro/values",
            action=Action.POST,
            data={"uid": 406, "value": 4215},
        )
    )


async def test_acknowledge_event(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    device_registry: DeviceRegistry,
) -> None:
    """Test set_finish_in service."""
    config_entry = await setup_config_entry(hass, CONFIG_ENTRIES[0])
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, MOCK_AES_DEVICE_ID), config_entry.entry_id
    )

    await hass.services.async_call(
        DOMAIN,
        SERVICE_ACKNOWLEDGE_EVENT,
        {
            ATTR_DEVICE_ID: device.id,
            "event": "Test.Event1",
        },
        blocking=True,
    )
    mock_appliance.session.send_sync.assert_awaited_once_with(
        Message(
            resource="/ro/values",
            action=Action.POST,
            data={"uid": 301, "value": 800},
        )
    )

    mock_appliance.session.send_sync.side_effect = CodeResponsError(code=400, resource="/ro/values")
    with pytest.raises(
        HomeAssistantError,
        check=lambda e: (
            e.translation_key == "code_respons"
            and e.translation_placeholders == {"message": "400 BadRequest"}
        ),
    ):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_ACKNOWLEDGE_EVENT,
            {
                ATTR_DEVICE_ID: device.id,
                "event": "Test.Event1",
            },
            blocking=True,
        )

    with pytest.raises(
        ServiceValidationError, check=lambda e: e.translation_key == "event_unknown"
    ):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_ACKNOWLEDGE_EVENT,
            {
                ATTR_DEVICE_ID: device.id,
                "event": "Test.Not_existing_Event",
            },
            blocking=True,
        )


async def test_reject_event(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    device_registry: DeviceRegistry,
) -> None:
    """Test set_finish_in service."""
    config_entry = await setup_config_entry(hass, CONFIG_ENTRIES[0])
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, MOCK_AES_DEVICE_ID), config_entry.entry_id
    )

    await hass.services.async_call(
        DOMAIN,
        SERVICE_REJECT_EVENT,
        {
            ATTR_DEVICE_ID: device.id,
            "event": "Test.Event1",
        },
        blocking=True,
    )
    mock_appliance.session.send_sync.assert_awaited_once_with(
        Message(
            resource="/ro/values",
            action=Action.POST,
            data={"uid": 302, "value": 800},
        )
    )

    mock_appliance.session.send_sync.side_effect = CodeResponsError(code=400, resource="/ro/values")
    with pytest.raises(
        HomeAssistantError,
        check=lambda e: (
            e.translation_key == "code_respons"
            and e.translation_placeholders == {"message": "400 BadRequest"}
        ),
    ):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_REJECT_EVENT,
            {
                ATTR_DEVICE_ID: device.id,
                "event": "Test.Event1",
            },
            blocking=True,
        )

    with pytest.raises(
        ServiceValidationError, check=lambda e: e.translation_key == "event_unknown"
    ):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_REJECT_EVENT,
            {
                ATTR_DEVICE_ID: device.id,
                "event": "Test.Not_existing_Event",
            },
            blocking=True,
        )
