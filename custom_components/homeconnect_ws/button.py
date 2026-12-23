"""Button entities."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.button import ButtonEntity
from homeconnect_websocket.entities import Execution

from .entity import HCEntity
from .helpers import create_entities, error_decorator, start_program

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback
    from homeconnect_websocket.entities import ActiveProgram, Command, Event

    from . import HCConfigEntry, HCData
    from .entity_descriptions.descriptions_definitions import HCButtonEntityDescription

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    config_entry: HCConfigEntry,
    async_add_entites: AddEntitiesCallback,
) -> None:
    """Set up button platform."""
    entities = create_entities(
        {
            "button": HCButton,
            "start_button": HCStartButton,
            "acknowledge_button": HCAcknowledgeButton,
        },
        config_entry.runtime_data,
    )
    async_add_entites(entities)


class HCButton(HCEntity, ButtonEntity):
    """Abort Button Entity."""

    _entity: Command
    entity_description: HCButtonEntityDescription

    @error_decorator
    async def async_press(self) -> None:
        await self._entity.set_value(True)


class HCStartButton(HCEntity, ButtonEntity):
    """Start Button Entity."""

    _entity: ActiveProgram
    entity_description: HCButtonEntityDescription

    def __init__(
        self,
        entity_description: HCButtonEntityDescription,
        runtime_data: HCData,
    ) -> None:
        super().__init__(entity_description, runtime_data)
        # The availability also depends on the selected program
        if selected_program_entity := runtime_data.appliance.selected_program_entity:
            self._entities.append(selected_program_entity)

    @property
    def available(self) -> bool:
        if self._runtime_data.appliance.selected_program is None:
            return False
        available = super().available
        available &= self._runtime_data.appliance.selected_program.execution != Execution.NONE
        return available

    @error_decorator
    async def async_press(self) -> None:
        appliance = self._runtime_data.appliance
        await start_program(appliance, appliance.selected_program)


class HCAcknowledgeButton(HCEntity, ButtonEntity):
    """Acknowledge Event Button Entity."""

    _entity: Event
    entity_description: HCButtonEntityDescription

    @property
    def available(self) -> bool:
        return super().available and self._entity.value == "Present"

    @error_decorator
    async def async_press(self) -> None:
        await self._entity.acknowledge()
