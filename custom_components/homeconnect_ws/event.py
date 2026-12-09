"""Event entities."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.event import EventEntity

from .entity import HCEntity
from .helpers import create_entities

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback
    from homeconnect_websocket.entities import Entity as HcEntity

    from . import HCConfigEntry, HCData
    from .entity_descriptions.descriptions_definitions import HCEventEntityDescription


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    config_entry: HCConfigEntry,
    async_add_entites: AddEntitiesCallback,
) -> None:
    """Set up binary_sensor platform."""
    entities = create_entities({"event": HCEventSensor}, config_entry.runtime_data)
    async_add_entites(entities)


class HCEventSensor(HCEntity, EventEntity):
    """Event Entity."""

    entity_description: HCEventEntityDescription
    _last_state: Any | None

    def __init__(
        self,
        entity_description: HCEventEntityDescription,
        runtime_data: HCData,
    ) -> None:
        super().__init__(entity_description, runtime_data)
        self._attr_event_types = [entity_description.event_type]
        self._last_state = self._entity.value

    @property
    def available(self) -> bool:
        return (
            self._runtime_data.coordinator.connected
            or self._runtime_data.appliance.session.connected
        )

    async def callback(self, _: HcEntity) -> None:
        value = self._entity.value
        if value == "Present" and value != self._last_state:
            self._last_state = value
            self._trigger_event(self.entity_description.event_type)
            self.async_write_ha_state()
