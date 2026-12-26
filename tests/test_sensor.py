"""Tests for sensor entity."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from custom_components.homeconnect_ws.const import DOMAIN
from homeassistant.components.sensor import ATTR_OPTIONS
from homeassistant.components.sensor import DOMAIN as SENSOR_DOMAIN
from homeassistant.const import (
    ATTR_FRIENDLY_NAME,
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_UNKNOWN,
    UnitOfVolume,
)
from homeassistant.helpers import entity_registry as er

from . import setup_config_entry
from .const import CONFIG_ENTRIES, MOCK_APPLIANCE_INFO

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeconnect_websocket.testutils import MockAppliance


async def test_setup(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
) -> None:
    """Test setting up entity."""
    await setup_config_entry(hass, CONFIG_ENTRIES[0])

    state = hass.states.get("sensor.fake_brand_homeappliance_sensor")
    assert state
    assert state.name == "Fake_brand HomeAppliance Sensor"
    assert state.attributes[ATTR_FRIENDLY_NAME] == "Fake_brand HomeAppliance Sensor"

    state = hass.states.get("sensor.fake_brand_homeappliance_sensor_enum")
    assert state
    assert state.name == "Fake_brand HomeAppliance Sensor.Enum"
    assert state.attributes[ATTR_FRIENDLY_NAME] == "Fake_brand HomeAppliance Sensor.Enum"
    assert state.attributes[ATTR_OPTIONS] == ["Off", "On"]

    state = hass.states.get("sensor.fake_brand_homeappliance_sensor_event")
    assert state
    assert state.name == "Fake_brand HomeAppliance Sensor.Event"
    assert state.attributes[ATTR_FRIENDLY_NAME] == "Fake_brand HomeAppliance Sensor.Event"
    assert state.attributes[ATTR_OPTIONS] == ["Event2", "Event1", "No Event"]

    state = hass.states.get("sensor.fake_brand_homeappliance_activeprogram")
    assert state
    assert state.name == "Fake_brand HomeAppliance ActiveProgram"
    assert state.attributes[ATTR_FRIENDLY_NAME] == "Fake_brand HomeAppliance ActiveProgram"
    assert state.attributes[ATTR_OPTIONS] == [
        "Named Favorite",
        "favorite_002",
        "test_program_program1",
        "test_program_program2",
    ]


async def test_update(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
) -> None:
    """Test updating entity."""
    entity_id = "sensor.fake_brand_homeappliance_sensor"
    await setup_config_entry(hass, CONFIG_ENTRIES[0])

    await mock_appliance.entities["Test.Sensor"].update({"value": 5})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == "5"


async def test_update_enum(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
) -> None:
    """Test updating entity with enum."""
    entity_id = "sensor.fake_brand_homeappliance_sensor_enum"
    await setup_config_entry(hass, CONFIG_ENTRIES[0])

    await mock_appliance.entities["Test.Sensor.Enum"].update({"value": 0})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == "Off"

    await mock_appliance.entities["Test.Sensor.Enum"].update({"value": 1})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == "On"


async def test_update_value_fn(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
) -> None:
    """Test updating entity with value_fn."""
    entity_id = "sensor.fake_brand_homeappliance_water_consumed"
    await setup_config_entry(hass, CONFIG_ENTRIES[0])

    await mock_appliance.entities["Test.Sensor"].update({"value": 45300})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == "45.3"


async def test_update_value_fn_none(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
) -> None:
    """Test updating entity with value_fn when the value is None."""
    entity_id = "sensor.fake_brand_homeappliance_water_consumed"
    await setup_config_entry(hass, CONFIG_ENTRIES[0])

    await mock_appliance.entities["Test.Sensor"].update({"value": 45300})
    await mock_appliance.entities["Test.Sensor"].update({"value": None})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == STATE_UNKNOWN


@pytest.mark.parametrize(
    ("old_unit", "old_options"),
    [
        (UnitOfVolume.MILLILITERS, None),
        (
            UnitOfVolume.FLUID_OUNCES,
            {"suggested_unit_of_measurement": UnitOfVolume.FLUID_OUNCES},
        ),
    ],
)
async def test_fix_water_consumed_unit(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
    old_unit: UnitOfVolume,
    old_options: dict[str, str] | None,
) -> None:
    """Test existing entity with an invalid unit is switched to litres."""
    registry = er.async_get(hass)
    entity_id = registry.async_get_or_create(
        SENSOR_DOMAIN,
        DOMAIN,
        f"{MOCK_APPLIANCE_INFO['deviceID']}-sensor_water_consumed",
        unit_of_measurement=old_unit,
    ).entity_id
    registry.async_update_entity_options(entity_id, "sensor.private", old_options)
    await setup_config_entry(hass, CONFIG_ENTRIES[0])

    await mock_appliance.entities["Test.Sensor"].update({"value": 45300})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == "45.3"
    assert state.attributes[ATTR_UNIT_OF_MEASUREMENT] == UnitOfVolume.LITERS


async def test_update_event(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
) -> None:
    """Test updating event sensor."""
    entity_id = "sensor.fake_brand_homeappliance_sensor_event"
    await setup_config_entry(hass, CONFIG_ENTRIES[0])

    await mock_appliance.entities["Test.Event1"].update({"value": 0})
    await mock_appliance.entities["Test.Event2"].update({"value": 0})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == "No Event"

    await mock_appliance.entities["Test.Event1"].update({"value": 1})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == "Event1"

    await mock_appliance.entities["Test.Event2"].update({"value": 1})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == "Event2"

    await mock_appliance.entities["Test.Event2"].update({"value": 0})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == "Event1"


async def test_update_active_program(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
) -> None:
    """Test updating active program entity."""
    entity_id = "sensor.fake_brand_homeappliance_activeprogram"
    await setup_config_entry(hass, CONFIG_ENTRIES[0])

    await mock_appliance.entities["Test.ActiveProgram"].update({"value": 500})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == "test_program_program1"

    await mock_appliance.entities["Test.ActiveProgram"].update({"value": 502})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == "Named Favorite"
