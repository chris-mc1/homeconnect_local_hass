"""Test timelight entity discovery."""

from __future__ import annotations

from typing import TYPE_CHECKING

from custom_components.homeconnect_ws.entity_descriptions import get_available_entities
from homeconnect_websocket.entities import DeviceDescription, EntityDescription

if TYPE_CHECKING:
    from homeconnect_websocket.testutils import MockApplianceType


async def test_timelight(mock_homeconnect_appliance: MockApplianceType) -> None:
    """Map the TimeLight enum independently of the interior light."""
    name = "Dishcare.Dishwasher.Setting.TimeLight"
    description = DeviceDescription(
        setting=[
            EntityDescription(uid=1, name=name, enumeration={"0": "Off", "1": "On"}),
        ]
    )
    appliance = await mock_homeconnect_appliance(description=description)
    switches = get_available_entities(appliance)["switch"]
    assert [(s.entity, s.value_mapping) for s in switches] == [(name, ("On", "Off"))]

    appliance = await mock_homeconnect_appliance(description={})
    assert not get_available_entities(appliance)["switch"]
