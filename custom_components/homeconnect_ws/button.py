"""Button entities."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.button import ButtonEntity
from homeconnect_websocket.entities import Execution

from .entity import HCEntity
from .helpers import create_entities, entity_is_available, error_decorator

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback
    from homeconnect_websocket.entities import ActiveProgram, Command, Event
    from homeconnect_websocket.entities import Entity as HcEntity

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
            "start_pause_button": HCStartPauseButton,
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

    @property
    def available(self) -> bool:
        if self._runtime_data.appliance.selected_program is None:
            return False
        available = super().available
        available &= self._runtime_data.appliance.selected_program.execution != Execution.NONE
        return available

    @error_decorator
    async def async_press(self) -> None:
        await self._runtime_data.appliance.selected_program.start()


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


START_PAUSE_ACTIONS = {
    # action: (translation key, icon)
    "start": ("button_start_program", "mdi:play"),
    "pause": ("button_pause_program", "mdi:pause"),
    "resume": ("button_resume_program", "mdi:play-pause"),
}


class HCStartPauseButton(HCStartButton):
    """
    Start Button that also pauses and resumes.

    Starts the selected program, pauses it while running and resumes it while
    paused; name and icon follow the action.
    """

    def __init__(
        self,
        entity_description: HCButtonEntityDescription,
        runtime_data: HCData,
    ) -> None:
        super().__init__(entity_description, runtime_data)
        entities = self._runtime_data.appliance.entities
        self._operation_state: HcEntity | None = entities.get("BSH.Common.Status.OperationState")
        self._pause: Command = entities["BSH.Common.Command.PauseProgram"]
        self._resume: Command = entities["BSH.Common.Command.ResumeProgram"]
        self._entities.extend(
            entity for entity in (self._operation_state, self._pause, self._resume) if entity
        )

    @property
    def _action(self) -> str:
        state = str(self._operation_state.value).lower() if self._operation_state else ""
        if state == "run":
            return "pause"
        if state == "pause":
            return "resume"
        return "start"

    @property
    def _name_translation_key(self) -> str | None:
        platform_data = self.platform_data
        return (
            f"component.{platform_data.platform_name}.entity.{platform_data.domain}"
            f".{START_PAUSE_ACTIONS[self._action][0]}.name"
        )

    @property
    def name(self) -> str | None:
        return self._name_internal(
            self._device_class_name, self.platform_data.platform_translations
        )

    @property
    def icon(self) -> str:
        return START_PAUSE_ACTIONS[self._action][1]

    @property
    def available(self) -> bool:
        action = self._action
        if action == "start":
            return super().available
        conn = (
            self._runtime_data.coordinator.connected
            or self._runtime_data.appliance.session.connected
        )
        command = self._pause if action == "pause" else self._resume
        return conn and entity_is_available(command, self.entity_description.available_access)

    @error_decorator
    async def async_press(self) -> None:
        action = self._action
        if action == "pause":
            await self._pause.set_value(True)
        elif action == "resume":
            await self._resume.set_value(True)
        else:
            await self._runtime_data.appliance.selected_program.start()
