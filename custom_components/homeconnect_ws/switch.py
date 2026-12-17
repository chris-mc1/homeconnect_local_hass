"""Switch entities."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN
from .entity import HCEntity
from .helpers import create_entities, error_decorator

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from . import HCConfigEntry, HCData
    from .entity_descriptions.descriptions_definitions import HCSwitchEntityDescription

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    config_entry: HCConfigEntry,
    async_add_entites: AddEntitiesCallback,
) -> None:
    """Set up switch platform."""
    entities = create_entities(
        {"switch": HCSwitch, "mains_power_switch": HCMainsPowerSwitch},
        config_entry.runtime_data,
    )
    async_add_entites(entities)


class HCSwitch(HCEntity, SwitchEntity):
    """Switch Entity."""

    entity_description: HCSwitchEntityDescription

    def __init__(
        self,
        entity_description: HCSwitchEntityDescription,
        runtime_data: HCData,
    ) -> None:
        super().__init__(entity_description, runtime_data)
        self._value_mapping: tuple[str, str] = entity_description.value_mapping

    @property
    def is_on(self) -> bool:
        if self._value_mapping:
            if self._value_mapping[0] == self._entity.value:
                return True
            if self._value_mapping[1] == self._entity.value:
                return False
            return None
        return bool(self._entity.value)

    @error_decorator
    async def async_turn_on(self, **kwargs: Any) -> None:
        if self._value_mapping:
            await self._entity.set_value(self._value_mapping[0])
        else:
            await self._entity.set_value(True)

    @error_decorator
    async def async_turn_off(self, **kwargs: Any) -> None:
        if self._value_mapping:
            await self._entity.set_value(self._value_mapping[1])
        else:
            await self._entity.set_value(False)


class HCMainsPowerSwitch(HCSwitch):
    """
    Power switch for appliances that can only be switched off.

    PowerState is read-only, switching off uses the MainsPowerOff command.
    A switched off appliance drops its connection, so a lost connection
    is shown as off instead of unavailable.
    """

    @property
    def _connected(self) -> bool:
        return (
            self._runtime_data.coordinator.connected
            or self._runtime_data.appliance.session.connected
        )

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return self._connected and self._entity.value == "On"

    async def async_turn_on(self, **kwargs: Any) -> None:
        if self.is_on:
            return
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="power_on_not_supported"
        )

    @error_decorator
    async def async_turn_off(self, **kwargs: Any) -> None:
        if not self._connected:
            return
        await self._runtime_data.appliance.entities["BSH.Common.Command.MainsPowerOff"].set_value(
            True
        )
