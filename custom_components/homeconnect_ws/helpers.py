"""Helper functions."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from homeassistant.exceptions import HomeAssistantError
from homeconnect_websocket import HomeAppliance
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

    from homeconnect_websocket.entities import Access, DeviceDescription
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
