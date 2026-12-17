"""Select entities."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.select import SelectEntity
from homeconnect_websocket.entities import Execution

from .entity import HCEntity
from .helpers import create_entities, error_decorator

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback
    from homeconnect_websocket.entities import SelectedProgram

    from . import HCConfigEntry, HCData
    from .entity_descriptions.descriptions_definitions import HCSelectEntityDescription
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    config_entry: HCConfigEntry,
    async_add_entites: AddEntitiesCallback,
) -> None:
    """Set up select platform."""
    entities = create_entities(
        {"select": HCSelect, "program": HCProgram},
        config_entry.runtime_data,
    )
    async_add_entites(entities)


class HCSelect(HCEntity, SelectEntity):
    """Select Entity."""

    entity_description: HCSelectEntityDescription
    _rev_options: dict[str, str]

    def __init__(
        self,
        entity_description: HCSelectEntityDescription,
        runtime_data: HCData,
    ) -> None:
        super().__init__(entity_description, runtime_data)

        self._rev_options = {}
        if entity_description.options:
            self._attr_options = entity_description.options
        elif self._entity.enum:
            self._attr_options = []
            if self.entity_description.has_state_translation:
                for value in self._entity.enum.values():
                    self._attr_options.append(str(value).lower())
            else:
                for value in self._entity.enum.values():
                    self._attr_options.append(str(value))

        if self.entity_description.has_state_translation and self._entity.enum:
            for value in self._entity.enum.values():
                self._rev_options[str(value).lower()] = value

    @property
    def options(self) -> list[str]:
        if self.entity_description.options or not self._entity.enum:
            return self._attr_options
        # only offer values inside the range the appliance currently allows
        # (e.g. washer temperature/spin speed depend on the selected program)
        minimum = getattr(self._entity, "min", None)
        maximum = getattr(self._entity, "max", None)
        options = []
        for key, value in sorted(self._entity.enum.items()):
            if minimum is not None and maximum is not None and not minimum <= key <= maximum:
                continue
            if self.entity_description.has_state_translation:
                options.append(str(value).lower())
            else:
                options.append(str(value))
        return options or self._attr_options

    @property
    def current_option(self) -> str:
        if self.entity_description.has_state_translation:
            value = str(self._entity.value).lower()
            if value in self._attr_options:
                return value
        value = str(self._entity.value)
        if value in self._attr_options:
            return value
        return None

    @error_decorator
    async def async_select_option(self, option: str) -> None:
        if self._rev_options:
            option = self._rev_options[option]
        await self._entity.set_value(option)


class HCProgram(HCSelect):
    """Program select Entity."""

    _entity: SelectedProgram

    def __init__(
        self,
        entity_description: HCSelectEntityDescription,
        runtime_data: HCData,
    ) -> None:
        super().__init__(entity_description, runtime_data)
        self._programs = entity_description.mapping
        self._rev_programs = {value: key for key, value in self._programs.items()}
        # update the option list when a program becomes (un)available
        for name in self._programs:
            if program := self._runtime_data.appliance.programs.get(name):
                self._entities.append(program)

    @property
    def options(self) -> list[str] | None:
        programs = self._runtime_data.appliance.programs
        selected = self._runtime_data.appliance.selected_program
        options = []
        for name, option in self._programs.items():
            program = programs.get(name)
            # empty memory slots etc. are reported as not available
            if program is not None and program.available is False and program is not selected:
                continue
            options.append(option)
        return options

    @property
    def current_option(self) -> list[str] | None:
        if self._runtime_data.appliance.selected_program:
            if self._runtime_data.appliance.selected_program.name in self._programs:
                return self._programs[self._runtime_data.appliance.selected_program.name]
            return self._runtime_data.appliance.selected_program.name
        return None

    @error_decorator
    async def async_select_option(self, option: str) -> None:
        selected_program = self._runtime_data.appliance.programs[self._rev_programs[option]]
        if selected_program.execution in (Execution.SELECT_ONLY, Execution.SELECT_AND_START):
            # Select the program without carrying over the option values of the
            # previous program: the appliance applies the new program's defaults.
            # Some appliances (e.g. Bosch WTY877H8IT dryer) do not report
            # fullOptionSet for activeProgram, so the library defaults to sending
            # every option and the appliance answers ProcessStateNotCompliant.
            await selected_program.select(override_options=True)
        elif selected_program.execution == Execution.START_ONLY:
            await selected_program.start()
