"""Tests for event sensor entity."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from homeassistant.components.event import EventEntityStateAttribute
from homeassistant.const import ATTR_FRIENDLY_NAME, STATE_UNKNOWN

from . import setup_config_entry
from .const import CONFIG_ENTRIES

if TYPE_CHECKING:
    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant
    from homeconnect_websocket.testutils import MockAppliance


async def test_setup(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
) -> None:
    """Test setting up entity."""
    await setup_config_entry(hass, CONFIG_ENTRIES[0])

    state = hass.states.get("event.fake_brand_homeappliance_event")
    assert state
    assert state.state == STATE_UNKNOWN
    assert state.name == "Fake_brand HomeAppliance Event"
    assert state.attributes[ATTR_FRIENDLY_NAME] == "Fake_brand HomeAppliance Event"


async def test_event_on(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test event triggered by on."""
    await setup_config_entry(hass, CONFIG_ENTRIES[0])

    start_time_str = "2026-12-09T11:06:53.493+00:00"
    start_time = datetime.strptime(start_time_str, "%Y-%m-%dT%H:%M:%S.%f%z")
    freezer.move_to(start_time)

    await mock_appliance.entities["Test.Event1"].update({"value": 1})
    await hass.async_block_till_done()

    state = hass.states.get("event.fake_brand_homeappliance_event")
    assert state
    assert state.state == start_time_str
    assert state.attributes[EventEntityStateAttribute.EVENT_TYPE] == "test_event"


async def test_event_off(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test event not triggered by off state."""
    await setup_config_entry(hass, CONFIG_ENTRIES[0])

    start_time_str = "2026-12-09T11:06:53.493+00:00"
    start_time = datetime.strptime(start_time_str, "%Y-%m-%dT%H:%M:%S.%f%z")
    freezer.move_to(start_time)

    await mock_appliance.entities["Test.Event1"].update({"value": 1})
    await hass.async_block_till_done()

    start_time.min = 7
    freezer.move_to(start_time)

    await mock_appliance.entities["Test.Event1"].update({"value": 0})
    await hass.async_block_till_done()

    state = hass.states.get("event.fake_brand_homeappliance_event")
    assert state
    assert state.state == start_time_str


async def test_event_repeat(
    hass: HomeAssistant,
    mock_appliance: MockAppliance,
    patch_entity_description: None,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test event not triggered by repeated on state."""
    await setup_config_entry(hass, CONFIG_ENTRIES[0])

    start_time_str = "2026-12-09T11:06:53.493+00:00"
    start_time = datetime.strptime(start_time_str, "%Y-%m-%dT%H:%M:%S.%f%z")
    freezer.move_to(start_time)

    await mock_appliance.entities["Test.Event1"].update({"value": 1})
    await hass.async_block_till_done()

    state = hass.states.get("event.fake_brand_homeappliance_event")
    assert state
    assert state.state == start_time_str

    start_time.min = 7
    freezer.move_to(start_time)

    await mock_appliance.entities["Test.Event1"].update({"value": 1})
    await hass.async_block_till_done()

    state = hass.states.get("event.fake_brand_homeappliance_event")
    assert state
    assert state.state == start_time_str
