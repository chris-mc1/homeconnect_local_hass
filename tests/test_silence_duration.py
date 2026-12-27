"""Test silence duration entity discovery."""

from __future__ import annotations

from typing import TYPE_CHECKING

from custom_components.homeconnect_ws.entity_descriptions import get_available_entities
from homeconnect_websocket.entities import DeviceDescription, EntityDescription

if TYPE_CHECKING:
    from homeconnect_websocket.testutils import MockApplianceType


async def test_silence_duration(mock_homeconnect_appliance: MockApplianceType) -> None:
    """Each duration should work independently of the SilenceOnDemand option."""
    default = "Dishcare.Dishwasher.Setting.SilenceOnDemandDefaultTime"
    remaining = "Dishcare.Dishwasher.Status.SilenceOnDemandRemainingTime"
    appliance = await mock_homeconnect_appliance(
        description=DeviceDescription(
            setting=[EntityDescription(uid=1, name=default)],
        )
    )
    entities = get_available_entities(appliance)
    (number,) = entities["number"]
    assert number.entity == default
    assert number.native_unit_of_measurement == "s"
    assert not entities["sensor"]

    appliance = await mock_homeconnect_appliance(
        description=DeviceDescription(
            status=[EntityDescription(uid=2, name=remaining)],
        )
    )
    entities = get_available_entities(appliance)
    (sensor,) = entities["sensor"]
    assert sensor.entity == remaining
    assert sensor.native_unit_of_measurement == "s"
    assert sensor.suggested_unit_of_measurement == "min"
    assert not entities["number"]
