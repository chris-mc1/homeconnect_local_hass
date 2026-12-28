"""Tests for event sensor entity."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from homeassistant.components.event import EventEntityCapabilityAttribute, EventEntityStateAttribute
from homeassistant.const import ATTR_FRIENDLY_NAME, STATE_UNKNOWN

from . import setup_config_entry
from .const import CONFIG_ENTRIES

if TYPE_CHECKING:
    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant
    from homeconnect_websocket.testutils import MockAppliance


DATETIME_1_STR = "2026-12-09T11:06:53.493+00:00"
DATETIME_2_STR = "2026-12-09T11:07:53.493+00:00"
DATETIME_1 = datetime.strptime(DATETIME_1_STR, "%Y-%m-%dT%H:%M:%S.%f%z")
DATETIME_2 = datetime.strptime(DATETIME_2_STR, "%Y-%m-%dT%H:%M:%S.%f%z")


async def test_setup(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
) -> None:
    """Test setting up entity."""
    await setup_config_entry(hass, CONFIG_ENTRIES[0])

    state = hass.states.get("event.fake_brand_homeappliance_event_1")
    assert state
    assert state.state == STATE_UNKNOWN
    assert state.name == "Fake_brand HomeAppliance Event.1"
    assert state.attributes[ATTR_FRIENDLY_NAME] == "Fake_brand HomeAppliance Event.1"
    assert state.attributes[EventEntityCapabilityAttribute.EVENT_TYPES] == [
        "test_event_1",
        "test_event_2",
    ]

    state = hass.states.get("event.fake_brand_homeappliance_event_2")
    assert state
    assert state.state == STATE_UNKNOWN
    assert state.name == "Fake_brand HomeAppliance Event.2"
    assert state.attributes[ATTR_FRIENDLY_NAME] == "Fake_brand HomeAppliance Event.2"
    assert state.attributes[EventEntityCapabilityAttribute.EVENT_TYPES] == [
        "test_event_1_on",
        "test_event_1_off",
    ]


async def test_event_on(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test event triggered by on."""
    await setup_config_entry(hass, CONFIG_ENTRIES[0])

    freezer.move_to(DATETIME_1)

    await mock_appliance.entities["Test.Event1"].update({"value": 1})
    await hass.async_block_till_done()

    state = hass.states.get("event.fake_brand_homeappliance_event_1")
    assert state
    assert state.state == DATETIME_1_STR
    assert state.attributes[EventEntityStateAttribute.EVENT_TYPE] == "test_event_1"

    state = hass.states.get("event.fake_brand_homeappliance_event_2")
    assert state
    assert state.state == DATETIME_1_STR
    assert state.attributes[EventEntityStateAttribute.EVENT_TYPE] == "test_event_1_on"

    freezer.move_to(DATETIME_2)

    await mock_appliance.entities["Test.Event2"].update({"value": 1})
    await hass.async_block_till_done()

    state = hass.states.get("event.fake_brand_homeappliance_event_1")
    assert state
    assert state.state == DATETIME_2_STR
    assert state.attributes[EventEntityStateAttribute.EVENT_TYPE] == "test_event_2"

    state = hass.states.get("event.fake_brand_homeappliance_event_2")
    assert state
    assert state.state == DATETIME_1_STR


async def test_event_off(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test event not triggered by off state."""
    await setup_config_entry(hass, CONFIG_ENTRIES[0])

    freezer.move_to(DATETIME_1)

    await mock_appliance.entities["Test.Event1"].update({"value": 1})
    await hass.async_block_till_done()

    freezer.move_to(DATETIME_2)

    await mock_appliance.entities["Test.Event1"].update({"value": 0})
    await hass.async_block_till_done()

    state = hass.states.get("event.fake_brand_homeappliance_event_1")
    assert state
    assert state.state == DATETIME_1_STR
    assert state.attributes[EventEntityStateAttribute.EVENT_TYPE] == "test_event_1"

    state = hass.states.get("event.fake_brand_homeappliance_event_2")
    assert state
    assert state.state == DATETIME_2_STR
    assert state.attributes[EventEntityStateAttribute.EVENT_TYPE] == "test_event_1_off"


async def test_event_repeat(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test event not triggered by repeated on state."""
    await setup_config_entry(hass, CONFIG_ENTRIES[0])

    freezer.move_to(DATETIME_1)

    await mock_appliance.entities["Test.Event1"].update({"value": 1})
    await hass.async_block_till_done()

    state = hass.states.get("event.fake_brand_homeappliance_event_1")
    assert state
    assert state.state == DATETIME_1_STR
    assert state.attributes[EventEntityStateAttribute.EVENT_TYPE] == "test_event_1"

    state = hass.states.get("event.fake_brand_homeappliance_event_2")
    assert state
    assert state.state == DATETIME_1_STR
    assert state.attributes[EventEntityStateAttribute.EVENT_TYPE] == "test_event_1_on"

    freezer.move_to(DATETIME_2)

    await mock_appliance.entities["Test.Event1"].update({"value": 1})
    await hass.async_block_till_done()

    state = hass.states.get("event.fake_brand_homeappliance_event_1")
    assert state
    assert state.state == DATETIME_1_STR
    assert state.attributes[EventEntityStateAttribute.EVENT_TYPE] == "test_event_1"

    state = hass.states.get("event.fake_brand_homeappliance_event_2")
    assert state
    assert state.state == DATETIME_1_STR
    assert state.attributes[EventEntityStateAttribute.EVENT_TYPE] == "test_event_1_on"
