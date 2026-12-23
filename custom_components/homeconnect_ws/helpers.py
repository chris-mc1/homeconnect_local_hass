"""Helper functions."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from homeassistant.exceptions import HomeAssistantError
from homeconnect_websocket import HomeAppliance
from homeconnect_websocket.entities import Access
from homeconnect_websocket.errors import (
    AccessError,
    CodeResponsError,
    HCConnectionError,
    NotConnectedError,
)

from .const import DOMAIN

if TYPE_CHECKING:
    import re
    from collections.abc import Awaitable, Callable, Coroutine

    from homeconnect_websocket.entities import DeviceDescription, Option, Program
    from homeconnect_websocket.entities import Entity as HcEntity
    from homeconnect_websocket.session import ConnectionState

    from . import HCData
    from .entity import HCEntity

_LOGGER = logging.getLogger(__name__)


def create_entities(
    entities_classes: dict[str, type[HCEntity]], runtime_data: HCData
) -> set[HCEntity]:
    """Create entities from entity_descriptions."""
    entities = set()
    for entity_key, entity_class in entities_classes.items():
        if entity_key in runtime_data.available_entity_descriptions:
            for entity_description in runtime_data.available_entity_descriptions[entity_key]:
                _LOGGER.debug("Creating Entity %s", entity_description.key)
                try:
                    entity = entity_class(
                        entity_description=entity_description, runtime_data=runtime_data
                    )
                except Exception:
                    _LOGGER.exception("Failed to create Entity %s", entity_description.key)
                else:
                    entities.add(entity)
    return entities


def merge_dicts(*args: dict[str, list]) -> dict[str, list]:
    """Merge multiple dictionaries of type dict[str, list]."""
    out_dict: dict[str, list] = {}
    for in_dict in args:
        for key, value in in_dict.items():
            if key not in out_dict:
                out_dict[key] = value
            else:
                out_dict[key].extend(value)
    return out_dict


@dataclass
class EntityMatch:
    """Returned by get_entities_from_regex."""

    entity: str
    groups: tuple[str]


def get_entities_from_regex(appliance: HomeAppliance, pattern: re.Pattern) -> list[EntityMatch]:
    """Get all entities matching the pattern."""
    return [
        EntityMatch(entity=entity, groups=match.groups())
        for entity in appliance.entities
        if (match := pattern.match(entity))
    ]


def get_groups_from_regex(appliance: HomeAppliance, pattern: re.Pattern) -> set[tuple[str]]:
    """Get all regex groups matching the pattern."""
    groups = set()
    for entity in appliance.entities:
        if (match := pattern.match(entity)) and match.groups() not in groups:
            groups.add(match.groups())
    return groups


def duration_to_seconds(data: dict) -> int:
    """Turn hours/minutes/seconds duration into seconds."""
    return (
        int(data.get("hours", 0)) * 3600
        + int(data.get("minutes", 0)) * 60
        + int(data.get("seconds", 0))
    )


def entity_is_available(entity: HcEntity, available_access: tuple[Access]) -> bool:
    """Check is HC entity is available."""
    available = True
    if hasattr(entity, "available"):
        available &= entity.available

    if hasattr(entity, "access"):
        available &= entity.access in available_access
    return available


def _is_sendable(option: Option, value: Any) -> bool:
    """Check if the Appliance can accept the value for a program option."""
    if option.access != Access.READ_WRITE or option.available is False or value is None:
        return False
    if isinstance(value, int | float) and not isinstance(value, bool) and not option.enum:
        if option.min is not None and value < option.min:
            return False
        if option.max is not None and value > option.max:
            return False
    return True


def get_program_defaults(description: DeviceDescription) -> dict[int, dict[int, Any]]:
    """Get the default option values of every program from the device description."""
    return {
        program["uid"]: {
            option["refUID"]: option["default"]
            for option in program.get("options", [])
            if option.get("default") is not None
        }
        for program in description.get("program", [])
    }


async def select_program(
    appliance: HomeAppliance, program: Program, defaults: dict[int, Any]
) -> None:
    """
    Select a program with its default options.

    Appliances with a full option set need a valid value for every option, but the current
    values belong to the previously selected program. So the defaults of the new program are
    used and the current value only for options without a default.
    """
    options = {}
    root = appliance.selected_program_entity
    if root is not None and root.full_option_set:
        for option in program._options:  # noqa: SLF001
            value = option.value_shadow
            if option.uid in defaults:
                value = option._type(defaults[option.uid])  # noqa: SLF001
            if _is_sendable(option, value):
                options[option.uid] = value
    await program.select(options, override_options=True)


async def start_program(
    appliance: HomeAppliance, program: Program, options: dict[int, Any] | None = None
) -> None:
    """
    Start a program with the current options.

    Appliances reject the whole request if it contains a single option which has no value,
    is not available or is out of range, so these are left out.
    """
    start_options = dict(options or {})
    roots = (appliance.selected_program_entity, appliance.active_program_entity)
    if any(root is not None and root.full_option_set for root in roots):
        for option in program._options:  # noqa: SLF001
            if option.uid not in start_options and _is_sendable(option, option.value_shadow):
                start_options[option.uid] = option.value_shadow
    await program.start(start_options, override_options=True)


def error_decorator[T](func: Callable[..., Coroutine[T]]) -> Callable[..., Coroutine[T]]:
    """Catches HomeConnect Errors and raise HomeAssistantError."""

    async def wrap(*args: Any, **kwargs: Any) -> Any:
        try:
            return await func(*args, **kwargs)
        except AccessError:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="access_error",
            ) from None
        except CodeResponsError as exc:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="code_respons",
                translation_placeholders={"message": exc.message},
            ) from None
        except NotConnectedError:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="not_connected",
            ) from None
        except HCConnectionError as exc:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="connection_error",
            ) from exc
        except TimeoutError as exc:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="timeout_error",
            ) from exc

    return wrap


def create_appliance(  # noqa: PLR0913, PLR0917
    description: DeviceDescription,
    host: str,
    app_id: str,
    psk64: str,
    iv64: str | None = None,
    connection_callback: Callable[[ConnectionState], Awaitable[None]] | None = None,
) -> HomeAppliance:
    """Create a new HomeAppliance."""
    return HomeAppliance(
        description=description,
        host=host,
        app_name="Homeassistant",
        app_id=app_id,
        psk64=psk64,
        iv64=iv64,
        connection_callback=connection_callback,
    )
