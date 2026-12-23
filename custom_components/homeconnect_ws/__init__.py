"""The Home Connect Websocket integration."""

from __future__ import annotations

import contextlib
import logging
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import probatio
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_DESCRIPTION
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.device_registry import (
    CONNECTION_NETWORK_MAC,
    DeviceInfo,
    format_mac,
)
from homeassistant.helpers.service import async_extract_config_entry_ids, async_get_config_entry
from homeassistant.helpers.storage import STORAGE_DIR
from homeassistant.util.hass_dict import HassKey
from homeconnect_websocket import (
    DeviceDescription,
    Entity,
    parse_device_description,
)

from .const import (
    CONF_APPLIANCE_INFO,
    CONF_DESCRIPTION_FILENAME,
    CONF_DEV_OVERRIDE_HOST,
    CONF_DEV_OVERRIDE_PSK,
    CONF_FEATURE_FILENAME,
    DOMAIN,
    PLATFORMS,
    SERVICE_ACKNOWLEDGE_EVENT,
    SERVICE_REJECT_EVENT,
    SERVICE_SET_FINISH_IN,
    SERVICE_SET_START_IN,
    SERVICE_START_PROGRAM,
)
from .coordinator import HomeConnectCoordinator
from .entity_descriptions import get_available_entities
from .helpers import duration_to_seconds, error_decorator

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse
    from homeassistant.helpers.typing import ConfigType
    from homeconnect_websocket import HomeAppliance
    from homeconnect_websocket.entities import Program

    from .entity_descriptions import _EntityDescriptionsType

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = probatio.Schema(
    {
        DOMAIN: {
            probatio.Optional(CONF_DEV_OVERRIDE_HOST): str,
            probatio.Optional(CONF_DEV_OVERRIDE_PSK): str,
        }
    },
    extra=probatio.ALLOW_EXTRA,
)


@dataclass
class HCData:
    """Dataclass for runtime data."""

    appliance: HomeAppliance
    device_info: DeviceInfo
    available_entity_descriptions: _EntityDescriptionsType
    coordinator: HomeConnectCoordinator


@dataclass
class HCConfig:
    """Dataclass for hass.data."""

    override_host: str | None = None
    override_psk: str | None = None


type HCConfigEntry = ConfigEntry[HCData]

HC_KEY: HassKey[HCConfig] = HassKey(DOMAIN)


def _get_program_or_raise(config_entry: HCConfigEntry, name: str) -> Program:
    """Get a Program by its key or by its name in the Program select."""
    programs = config_entry.runtime_data.appliance.programs
    if name in programs:
        return programs[name]
    mapping = {}
    for description in config_entry.runtime_data.available_entity_descriptions.get("program", []):
        mapping.update(description.mapping or {})
    for key, option in mapping.items():
        if option == name and key in programs:
            return programs[key]
    raise ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key="program_not_available",
        translation_placeholders={"program": name},
    )


def _get_options_or_raise(appliance: HomeAppliance, options: dict) -> dict[int, Any]:
    """Map option keys to their uid."""
    option_values = {}
    for key, value in options.items():
        entity = appliance.entities.get(key)
        if entity is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="option_not_available",
                translation_placeholders={"option": key},
            )
        option_values[entity.uid] = value
    return option_values


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:  # noqa: PLR0915
    """Set up integration global config."""
    hass.data.setdefault(DOMAIN, HCConfig())
    if DOMAIN in config:
        hass.data[HC_KEY].override_host = config[DOMAIN].get(CONF_DEV_OVERRIDE_HOST)
        hass.data[HC_KEY].override_psk = config[DOMAIN].get(CONF_DEV_OVERRIDE_PSK)

    def _get_entity_or_raise(appliance: HomeAppliance, key: str, error_key: str) -> Entity:
        entity = appliance.entities.get(key)
        if not entity:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key=error_key,
            )
        return entity

    @error_decorator
    async def handle_start_program(call: ServiceCall) -> ServiceResponse:
        config_entry_id = (await async_extract_config_entry_ids(call)).pop()
        config_entry: HCConfigEntry = async_get_config_entry(hass, DOMAIN, config_entry_id)
        options = {}
        appliance = config_entry.runtime_data.appliance
        if "start_in" in call.data:
            entity = _get_entity_or_raise(
                appliance, "BSH.Common.Option.StartInRelative", "start_in_not_available"
            )
            options[entity.uid] = duration_to_seconds(call.data["start_in"])

        if "finish_in" in call.data:
            entity = _get_entity_or_raise(
                appliance, "BSH.Common.Option.FinishInRelative", "finish_in_not_available"
            )
            options[entity.uid] = duration_to_seconds(call.data["finish_in"])

        options.update(_get_options_or_raise(appliance, call.data.get("options", {})))

        if "program" in call.data:
            # Start the given Program directly, without selecting it first.
            # Some appliances (e.g. ovens in standby) don't accept a selection,
            # but do accept starting a Program.
            program = _get_program_or_raise(config_entry, call.data["program"])
        elif appliance.selected_program:
            program = appliance.selected_program
        else:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="no_program_selected",
            )
        await program.start(options)

    @error_decorator
    async def handle_set_start_in(call: ServiceCall) -> ServiceResponse:
        config_entry_id = (await async_extract_config_entry_ids(call)).pop()
        config_entry: HCConfigEntry = async_get_config_entry(hass, DOMAIN, config_entry_id)
        appliance = config_entry.runtime_data.appliance
        entity = _get_entity_or_raise(
            appliance, "BSH.Common.Option.StartInRelative", "start_in_not_available"
        )
        await entity.set_value(duration_to_seconds(call.data["start_in"]))

    @error_decorator
    async def handle_set_finish_in(call: ServiceCall) -> ServiceResponse:
        config_entry_id = (await async_extract_config_entry_ids(call)).pop()
        config_entry: HCConfigEntry = async_get_config_entry(hass, DOMAIN, config_entry_id)
        appliance = config_entry.runtime_data.appliance
        entity = _get_entity_or_raise(
            appliance, "BSH.Common.Option.FinishInRelative", "finish_in_not_available"
        )
        await entity.set_value(duration_to_seconds(call.data["finish_in"]))

    @error_decorator
    async def handle_acknowledge_event(call: ServiceCall) -> ServiceResponse:
        config_entry_id = (await async_extract_config_entry_ids(call)).pop()
        config_entry: HCConfigEntry = async_get_config_entry(hass, DOMAIN, config_entry_id)
        appliance = config_entry.runtime_data.appliance
        event = appliance.events.get(call.data["event"])
        if event is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="event_unknown",
            )
        await event.acknowledge()

    @error_decorator
    async def handle_reject_event(call: ServiceCall) -> ServiceResponse:
        config_entry_id = (await async_extract_config_entry_ids(call)).pop()
        config_entry: HCConfigEntry = async_get_config_entry(hass, DOMAIN, config_entry_id)
        appliance = config_entry.runtime_data.appliance
        event = appliance.events.get(call.data["event"])
        if event is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="event_unknown",
            )
        await event.reject()

    hass.services.async_register(DOMAIN, SERVICE_ACKNOWLEDGE_EVENT, handle_acknowledge_event)
    hass.services.async_register(DOMAIN, SERVICE_REJECT_EVENT, handle_reject_event)
    hass.services.async_register(DOMAIN, SERVICE_START_PROGRAM, handle_start_program)
    hass.services.async_register(DOMAIN, SERVICE_SET_START_IN, handle_set_start_in)
    hass.services.async_register(DOMAIN, SERVICE_SET_FINISH_IN, handle_set_finish_in)
    return True


def load_description(storage_dir: Path, config_entry: HCConfigEntry) -> DeviceDescription:
    """Load device description from file."""
    with (storage_dir / config_entry.data[CONF_DESCRIPTION_FILENAME]).open() as file:
        device_description_xml = file.read()
    with (storage_dir / config_entry.data[CONF_FEATURE_FILENAME]).open() as file:
        feature_mapping_xml = file.read()
    description = parse_device_description(device_description_xml, feature_mapping_xml)
    description["info"].update(config_entry.data[CONF_APPLIANCE_INFO])
    return description


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: HCConfigEntry,
) -> bool:
    """Set up this integration using config entry."""
    if config_entry.version == 1:
        _LOGGER.debug("Setting up %s", config_entry.data[CONF_DESCRIPTION]["info"].get("model"))
        description = deepcopy(config_entry.data[CONF_DESCRIPTION])
    else:
        _LOGGER.debug("Setting up %s", config_entry.data[CONF_APPLIANCE_INFO].get("model"))
        storage_dir = Path(hass.config.path(STORAGE_DIR, DOMAIN))
        description = await hass.async_add_executor_job(load_description, storage_dir, config_entry)

    coordinator = HomeConnectCoordinator(hass, config_entry, description)

    appliance = coordinator.appliance
    device_info = DeviceInfo(
        hw_version=appliance.info.get("hwVersion"),
        identifiers={(DOMAIN, config_entry.unique_id)},
        model=f"{appliance.info.get('type')}",
        model_id=appliance.info.get("vib"),
        sw_version=appliance.info.get("swVersion"),
    )

    if mac := appliance.info.get("mac"):
        device_info.connections = {(CONNECTION_NETWORK_MAC, format_mac(mac))}

    if brand := appliance.info.get("brand"):
        device_info.manufacturer = brand.capitalize()

    if (type_ := appliance.info.get("type")) and brand:
        device_info.name = f"{brand.capitalize()} {type_}"

    available_entities = get_available_entities(appliance)

    config_entry.runtime_data = HCData(
        appliance=appliance,
        device_info=device_info,
        available_entity_descriptions=available_entities,
        coordinator=coordinator,
    )

    await coordinator.async_config_entry_first_refresh()
    await hass.config_entries.async_forward_entry_setups(config_entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HCConfigEntry) -> bool:
    """Unload a config entry."""
    if entry.version == 1:
        _LOGGER.debug("Unloading %s", entry.data[CONF_DESCRIPTION]["info"].get("vib"))
    else:
        _LOGGER.debug("Unloading %s", entry.data[CONF_APPLIANCE_INFO].get("vib"))

    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.coordinator.close()
    return unload_ok


async def async_migrate_entry(hass: HomeAssistant, config_entry: HCConfigEntry) -> bool:  # noqa: ARG001
    """Migrate config entry."""
    return True


async def async_remove_entry(hass: HomeAssistant, config_entry: HCConfigEntry) -> None:
    """Remove a config entry."""

    def remove_files(storage_dir: Path, config_entry: HCConfigEntry) -> None:
        """Remove profile files."""
        with contextlib.suppress(FileNotFoundError):
            (storage_dir / Path(config_entry.data[CONF_DESCRIPTION_FILENAME])).unlink()
        with contextlib.suppress(FileNotFoundError):
            (storage_dir / Path(config_entry.data[CONF_FEATURE_FILENAME])).unlink()
        with contextlib.suppress(FileNotFoundError, OSError):
            (storage_dir / Path(config_entry.data[CONF_DESCRIPTION_FILENAME])).parent.rmdir()

    if config_entry.version >= 2:
        storage_dir = Path(hass.config.path(STORAGE_DIR, DOMAIN))
        await hass.async_add_executor_job(remove_files, storage_dir, config_entry)
