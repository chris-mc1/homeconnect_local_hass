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


async def test_start_program_named_with_options(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    device_registry: DeviceRegistry,
) -> None:
    """Test starting a named program sends only the given options."""
    config_entry = await setup_config_entry(hass, CONFIG_ENTRIES[0])
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, MOCK_AES_DEVICE_ID), config_entry.entry_id
    )

    await hass.services.async_call(
        DOMAIN,
        SERVICE_START_PROGRAM,
        {
            ATTR_DEVICE_ID: device.id,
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
    device_registry: DeviceRegistry,
) -> None:
    """Test starting a named program without options sends no option values."""
    config_entry = await setup_config_entry(hass, CONFIG_ENTRIES[0])
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, MOCK_AES_DEVICE_ID), config_entry.entry_id
    )

    await hass.services.async_call(
        DOMAIN,
        SERVICE_START_PROGRAM,
        {ATTR_DEVICE_ID: device.id, "program": "Test.Program.Program1"},
        blocking=True,
    )

    mock_appliance.session.send_sync.assert_awaited_once_with(
        Message(
            resource="/ro/activeProgram",
            action=Action.POST,
            data={"program": 500, "options": []},
        )
    )


async def test_start_program_select_only(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    device_registry: DeviceRegistry,
) -> None:
    """Test selecting a named program writes to SelectedProgram instead of starting it."""
    config_entry = await setup_config_entry(hass, CONFIG_ENTRIES[0])
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, MOCK_AES_DEVICE_ID), config_entry.entry_id
    )

    await hass.services.async_call(
        DOMAIN,
        SERVICE_START_PROGRAM,
        {
            ATTR_DEVICE_ID: device.id,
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
    assert {"uid": 401, "value": 3} in message.data["options"]


async def test_start_program_select_only_without_program(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    device_registry: DeviceRegistry,
) -> None:
    """Test select only without a program raises."""
    config_entry = await setup_config_entry(hass, CONFIG_ENTRIES[0])
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, MOCK_AES_DEVICE_ID), config_entry.entry_id
    )

    with pytest.raises(
        ServiceValidationError,
        check=lambda e: e.translation_key == "select_only_without_program",
    ):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_START_PROGRAM,
            {ATTR_DEVICE_ID: device.id, "select_only": True},
            blocking=True,
        )
    mock_appliance.session.send_sync.assert_not_awaited()


async def test_start_program_unknown_program(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    device_registry: DeviceRegistry,
) -> None:
    """Test starting an unknown program raises."""
    config_entry = await setup_config_entry(hass, CONFIG_ENTRIES[0])
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, MOCK_AES_DEVICE_ID), config_entry.entry_id
    )

    with pytest.raises(
        ServiceValidationError,
        check=lambda e: e.translation_key == "program_not_available",
    ):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_START_PROGRAM,
            {ATTR_DEVICE_ID: device.id, "program": "Test.Program.Unknown"},
            blocking=True,
        )
    mock_appliance.session.send_sync.assert_not_awaited()


async def test_start_program_unknown_option(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    device_registry: DeviceRegistry,
) -> None:
    """Test passing an unknown option raises."""
    config_entry = await setup_config_entry(hass, CONFIG_ENTRIES[0])
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, MOCK_AES_DEVICE_ID), config_entry.entry_id
    )

    with pytest.raises(
        ServiceValidationError,
        check=lambda e: e.translation_key == "option_not_available",
    ):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_START_PROGRAM,
            {
                ATTR_DEVICE_ID: device.id,
                "program": "Test.Program.Program1",
                "options": {"Test.Option.Unknown": 1},
            },
            blocking=True,
        )
    mock_appliance.session.send_sync.assert_not_awaited()


async def test_start_program_no_program_selected(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    device_registry: DeviceRegistry,
) -> None:
    """Test starting without a program while nothing is selected raises."""
    config_entry = await setup_config_entry(hass, CONFIG_ENTRIES[0])
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, MOCK_AES_DEVICE_ID), config_entry.entry_id
    )

    with pytest.raises(
        ServiceValidationError,
        check=lambda e: e.translation_key == "no_program_selected",
    ):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_START_PROGRAM,
            {ATTR_DEVICE_ID: device.id},
            blocking=True,
        )
    mock_appliance.session.send_sync.assert_not_awaited()


async def test_start_program_name_appliance_error(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    device_registry: DeviceRegistry,
) -> None:
    """Test an appliance error response to a named program start is reported."""
    config_entry = await setup_config_entry(hass, CONFIG_ENTRIES[0])
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, MOCK_AES_DEVICE_ID), config_entry.entry_id
    )
    mock_appliance.session.send_sync.side_effect = CodeResponsError(
        code=400, resource="/ro/activeProgram"
    )

    with pytest.raises(
        HomeAssistantError,
        check=lambda e: (
            e.translation_key == "code_respons"
            and e.translation_placeholders == {"message": "400 BadRequest"}
        ),
    ):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_START_PROGRAM,
            {ATTR_DEVICE_ID: device.id, "program": "Test.Program.Program1"},
            blocking=True,
        )
