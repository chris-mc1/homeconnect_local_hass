"""Event entities."""

from __future__ import annotations

from typing import TYPE_CHECKING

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
    _last_states: dict[str, bool | None]

    def __init__(
        self,
        entity_description: HCEventEntityDescription,
        runtime_data: HCData,
    ) -> None:
        super().__init__(entity_description, runtime_data)
        self._attr_event_types = []
        self._last_states = {}

        for entity_name, event_types in entity_description.events.items():
            if entity_name in runtime_data.appliance.entities:
                self._entities.append(self._runtime_data.appliance.entities[entity_name])
                if event_types.on is not None:
                    self._attr_event_types.append(event_types.on)
                if event_types.off is not None:
                    self._attr_event_types.append(event_types.off)
                self._last_states[entity_name] = None

    @property
    def available(self) -> bool:
        return (
            self._runtime_data.coordinator.connected
            or self._runtime_data.appliance.session.connected
        )

    async def callback(self, entity: HcEntity) -> None:
        is_on = entity.value == "Present"
        if is_on == self._last_states[entity.name]:
            return
        event_types = self.entity_description.events[entity.name]
        if is_on and event_types.on is not None:
            self._trigger_event(event_types.on)
            self.async_write_ha_state()
        elif event_types.off is not None:
            self._trigger_event(event_types.off)
            self.async_write_ha_state()
        self._last_states[entity.name] = is_on
