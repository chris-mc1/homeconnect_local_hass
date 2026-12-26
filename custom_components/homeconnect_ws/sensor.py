"""Sensor entities."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from aiohttp.client_exceptions import ClientConnectionResetError
from homeassistant.components.sensor import DEVICE_CLASS_UNITS, SensorDeviceClass, SensorEntity
from homeassistant.components.sensor import DOMAIN as SENSOR_DOMAIN
from homeassistant.const import UnitOfVolume
from homeassistant.helpers import entity_registry as er
from homeconnect_websocket import NotConnectedError
from propcache.api import cached_property

from .const import DOMAIN
from .entity import HCEntity
from .helpers import create_entities

_LOGGER = logging.getLogger(__name__)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from . import HCConfigEntry, HCData
    from .entity_descriptions.descriptions_definitions import HCSensorEntityDescription

PARALLEL_UPDATES = 0


def _fix_water_consumed_unit(hass: HomeAssistant, device_id: str) -> None:
    """
    Switch an existing water consumed sensor with an invalid unit to litres.

    Home Assistant keeps the unit an entity was registered with, and the UI only
    offers a unit selection when that unit is valid for the device class.
    """
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        SENSOR_DOMAIN, DOMAIN, f"{device_id}-sensor_water_consumed"
    )
    if entity_id is None:
        return
    unit = registry.async_get(entity_id).unit_of_measurement
    if unit not in DEVICE_CLASS_UNITS[SensorDeviceClass.WATER]:
        registry.async_update_entity_options(
            entity_id,
            f"{SENSOR_DOMAIN}.private",
            {"suggested_unit_of_measurement": UnitOfVolume.LITERS},
        )


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: HCConfigEntry,
    async_add_entites: AddEntitiesCallback,
) -> None:
    """Set up sensor platform."""
    _fix_water_consumed_unit(hass, config_entry.runtime_data.appliance.info["deviceID"])
    entities = create_entities(
        {
            "sensor": HCSensor,
            "event_sensor": HCEventSensor,
            "active_program": HCActiveProgram,
            "wifi": HCWiFI,
        },
        config_entry.runtime_data,
    )
    async_add_entites(entities)


class HCSensor(HCEntity, SensorEntity):
    """Sensor Entity."""

    entity_description: HCSensorEntityDescription

    def __init__(
        self,
        entity_description: HCSensorEntityDescription,
        runtime_data: HCData,
    ) -> None:
        super().__init__(entity_description, runtime_data)

        if self._entity is not None and self._entity.enum:
            if self.entity_description.has_state_translation:
                self._attr_options = [str(value).lower() for value in self._entity.enum.values()]
            else:
                self._attr_options = [str(value) for value in self._entity.enum.values()]

    @property
    def native_value(self) -> int | float | str:
        if self._entity.value is None:
            return None
        if self.entity_description.value_fn is not None:
            return self.entity_description.value_fn(self._entity)
        if self._entity.enum and self.entity_description.has_state_translation:
            return str(self._entity.value).lower()
        return self._entity.value


class HCEventSensor(HCEntity, SensorEntity):
    """Event Sensor Entity."""

    entity_description: HCSensorEntityDescription

    @property
    def native_value(self) -> str:
        if self.entity_description.options:
            for entity, value in zip(self._entities, self.entity_description.options, strict=False):
                if (entity.enum is not None and entity.value in {"Present", "Confirmed"}) or (
                    entity.enum is None and bool(entity.value)
                ):
                    return value
        return self.entity_description.options[-1]

    @property
    def available(self) -> bool:
        return (
            self._runtime_data.coordinator.connected
            or self._runtime_data.appliance.session.connected
        )


class HCActiveProgram(HCSensor):
    """Active Program Sensor Entity."""

    entity_description: HCSensorEntityDescription

    def __init__(
        self,
        entity_description: HCSensorEntityDescription,
        runtime_data: HCData,
    ) -> None:
        super().__init__(entity_description, runtime_data)
        self._attr_options = list(entity_description.mapping.values())

    @property
    def native_value(self) -> str | None:
        if self._runtime_data.appliance.active_program:
            if self._runtime_data.appliance.active_program.name in self.entity_description.mapping:
                return self.entity_description.mapping[
                    self._runtime_data.appliance.active_program.name
                ]
            return self._runtime_data.appliance.active_program.name
        return None


class HCWiFI(HCEntity, SensorEntity):
    """WiFi signal Sensor Entity with push-like updates."""

    _attr_should_poll = True

    def __init__(
        self,
        entity_description: HCSensorEntityDescription,
        runtime_data: HCData,
    ) -> None:
        super().__init__(entity_description, runtime_data)

    @cached_property
    def should_poll(self) -> bool:
        return True

    async def async_update(self) -> None:
        try:
            network_info = await self._runtime_data.appliance.get_network_config()
            if network_info and isinstance(network_info, list) and "rssi" in network_info[0]:
                self._attr_native_value = network_info[0]["rssi"]
            else:
                _LOGGER.debug("WiFi update failed: unexpected response format: %s", network_info)
        except ClientConnectionResetError:
            _LOGGER.debug("WiFi update failed: Connection reset")
        except NotConnectedError:
            _LOGGER.debug("WiFi update failed: Not connected")
