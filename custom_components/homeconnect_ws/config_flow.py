"""Config flow."""

from __future__ import annotations

import json
import logging
import random
import re
from asyncio import Event, open_connection, wait_for
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypedDict
from zipfile import ZipFile

import homeassistant.helpers.config_validation as cv
import probatio
from homeassistant.components.file_upload import process_uploaded_file
from homeassistant.config_entries import SOURCE_IGNORE, ConfigFlow
from homeassistant.const import (
    CONF_DEVICE,
    CONF_DEVICE_ID,
    CONF_HOST,
    CONF_MODE,
    CONF_NAME,
)
from homeassistant.helpers.selector import (
    FileSelector,
    FileSelectorConfig,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
)
from homeassistant.helpers.storage import STORAGE_DIR
from homeconnect_websocket import (
    AuthenticationError,
    ConnectionFailedError,
    ConnectionState,
    ParserError,
    parse_device_description,
)

from . import HC_KEY, HCConfig
from .const import (
    CONF_AES_IV,
    CONF_APPLIANCE_INFO,
    CONF_DESCRIPTION_FILENAME,
    CONF_FEATURE_FILENAME,
    CONF_FILE,
    CONF_MANUAL_HOST,
    CONF_PSK,
    DOMAIN,
)
from .helpers import create_appliance

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigFlowResult
    from homeassistant.core import HomeAssistant
    from homeassistant.data_entry_flow import FlowResult
    from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

    from . import HCConfigEntry

_LOGGER = logging.getLogger(__name__)

CONFIG_FILE_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_FILE): FileSelector(config=FileSelectorConfig(accept=".zip")),
    }
)
CONFIG_HOST_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_HOST): cv.string,
    }
)


class ProfileFileEntry(TypedDict):
    """Profile file entry dict."""

    info: dict
    device_description: bytes
    feature_mapping: bytes


def _process_zip_file(config_path: Path) -> dict[str, ProfileFileEntry]:
    """Process uploaded zip file."""
    profile_file = ZipFile(config_path)

    appliances = {}
    re_info = re.compile(".*.json$")
    infolist = profile_file.infolist()
    for file in infolist:
        if re_info.match(file.filename):
            appliance_info = json.load(profile_file.open(file))

            description_file_name = appliance_info["deviceDescriptionFileName"]
            feature_file_name = appliance_info["featureMappingFileName"]

            appliances[appliance_info["haId"]] = ProfileFileEntry(
                info=appliance_info,
                device_description=profile_file.open(description_file_name).read(),
                feature_mapping=profile_file.open(feature_file_name).read(),
            )
            _LOGGER.debug("Found Appliance %s", appliance_info["vib"])
    return appliances


def process_profile_file(hass: HomeAssistant, uploaded_file_id: str) -> dict[str, ProfileFileEntry]:
    """Process uploaded profile file."""
    with process_uploaded_file(hass, uploaded_file_id) as config_path:
        if config_path.suffix == ".zip":
            return _process_zip_file(config_path)
        msg = "Unexpected profile file suffix: %s"
        raise ValueError(msg, config_path.name)


def write_file(storage_dir: Path, name: str, file: bytes) -> None:
    """Write file."""
    path = storage_dir / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as f:
        f.write(file)


class HomeConnectConfigFlow(ConfigFlow, domain=DOMAIN):
    """HomeConnect Config flow."""

    VERSION = 2

    def __init__(self) -> None:
        super().__init__()
        self.errors = {}
        self.data = {}
        self.appliances: dict[str, ProfileFileEntry] = {}
        self.reauth_entry: HCConfigEntry = None
        self.global_config: HCConfig | None = None

    def _set_encryption_keys(self, appliance_info: dict) -> None:
        self.data[CONF_MODE] = appliance_info["connectionType"]
        if self.data[CONF_MODE] == "TLS":
            if CONF_HOST not in self.data:
                self.data[CONF_HOST] = (
                    f"{appliance_info['brand']}-{appliance_info['type']}-{appliance_info['haId']}"
                )
                _LOGGER.debug("Set Host to: %s", self.data[CONF_HOST])
            self.data[CONF_PSK] = appliance_info["key"]
        else:
            if CONF_HOST not in self.data:
                self.data[CONF_HOST] = appliance_info["haId"]
                _LOGGER.debug("Set Host to: %s", self.data[CONF_HOST])
            self.data[CONF_PSK] = appliance_info["key"]
            self.data[CONF_AES_IV] = appliance_info["iv"]
        _LOGGER.debug("Set Keys for %s Appliance", self.data[CONF_MODE])

        if self.global_config:
            if self.global_config.override_host is not None:
                # Dev mode host override
                self.data[CONF_HOST] = self.global_config.override_host
                self.data[CONF_MANUAL_HOST] = True
                _LOGGER.info("Host override: %s", self.data[CONF_HOST])
            if self.global_config.override_psk is not None:
                # Dev mode psk override
                self.data[CONF_PSK] = self.global_config.override_psk
                self.data[CONF_MODE] = "TLS"
                self.data[CONF_AES_IV] = None
                _LOGGER.info("PSK override")

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Handle a flow initialized by the user."""
        _LOGGER.debug("Config flow initialized by user")
        self.global_config = self.hass.data.get(HC_KEY)
        return await self.async_step_upload()

    async def async_step_upload(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Handle profile file upload."""
        if user_input is not None:
            _LOGGER.debug("Got Profile file")
            try:
                self.appliances = await self.hass.async_add_executor_job(
                    process_profile_file, self.hass, user_input[CONF_FILE]
                )
                _LOGGER.debug("Found %s Appliances in Profile file", len(self.appliances))

            except ParserError as exc:
                return self.async_abort(
                    reason="profile_file_parser_error",
                    description_placeholders={"error": exc.args[0]},
                )
            except (KeyError, ValueError):
                return self.async_abort(reason="invalid_profile_file")

            if not self.errors:
                if self.unique_id:
                    return await self.async_step_set_data()
                return await self.async_step_device_select()

        return self.async_show_form(
            step_id="upload", data_schema=CONFIG_FILE_SCHEMA, errors=self.errors
        )

    async def async_step_device_select(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle device selection."""
        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_DEVICE])
            return await self.async_step_set_data()

        appliance_options: list[SelectOptionDict] = []
        try:
            for appliance_id, appliance_info in self.appliances.items():
                existing_entry = self.hass.config_entries.async_entry_for_domain_unique_id(
                    self.handler, appliance_id
                )

                if not existing_entry or existing_entry.source == SOURCE_IGNORE:
                    brand = appliance_info["info"]["brand"]
                    appliance_type = appliance_info["info"]["type"]
                    vib = appliance_info["info"]["vib"]
                    appliance_name = f"{brand} {appliance_type} ({vib})"
                    appliance_options.append(
                        SelectOptionDict(
                            value=appliance_id,
                            label=appliance_name,
                        )
                    )
                else:
                    _LOGGER.debug("Found Setup Appliance %s", appliance_info["info"]["vib"])
        except KeyError:
            return self.async_abort(reason="invalid_profile_file")
        if len(appliance_options) == 0:
            _LOGGER.debug("No Appliances left to setup")
            return self.async_abort(reason="all_setup")
        if len(appliance_options) == 1:
            _LOGGER.debug("Only one Appliances left to setup")
            await self.async_set_unique_id(appliance_options[0]["value"])
            return await self.async_step_set_data()
        _LOGGER.debug("Found %s Appliances not setup", len(appliance_options))
        schema = probatio.Schema(
            {
                probatio.Required(CONF_DEVICE): SelectSelector(
                    SelectSelectorConfig(options=appliance_options, sort=True)
                )
            }
        )
        return self.async_show_form(step_id="device_select", data_schema=schema, errors=self.errors)

    async def async_step_test_connection(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Test connection with Appliance."""
        _LOGGER.debug("Testing connection to %s Appliance", self.data[CONF_MODE])
        self.errors = {}
        event = Event()

        appliance_profile = self.appliances[self.unique_id]
        device_description = parse_device_description(
            appliance_profile["device_description"],
            appliance_profile["feature_mapping"],
        )

        async def connection_callback(state: ConnectionState) -> None:
            if state == ConnectionState.CONNECTED:
                event.set()

        appliance = create_appliance(
            description=device_description,
            host=self.data[CONF_HOST],
            app_id=self.data[CONF_DEVICE_ID],
            psk64=self.data[CONF_PSK],
            iv64=self.data.get(CONF_AES_IV, None),
            connection_callback=connection_callback,
        )
        try:
            await appliance.connect()
            await wait_for(event.wait(), timeout=20)
            self.data[CONF_APPLIANCE_INFO] = appliance.info

        except AuthenticationError as ex:
            _LOGGER.debug("validate_config failed: %s", ex)
            if self.data[CONF_MODE] == "TLS":
                self.errors["base"] = "cannot_connect"
            else:
                return self.async_abort(reason="auth_failed")
        except (ConnectionFailedError, TimeoutError) as ex:
            _LOGGER.debug("validate_config failed: %s", ex)
            self.errors["base"] = "cannot_connect"
        finally:
            await appliance.close()
        if self.errors:
            _LOGGER.debug("Connection error, showing host step")
            return await self.async_step_host()
        _LOGGER.debug("config vaild, adding config entry")
        return await self.async_step_create_entry(self.data)

    async def async_step_host(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Handle Host setting."""
        if user_input is not None:
            self.data[CONF_MANUAL_HOST] = True
            self.data[CONF_HOST] = user_input[CONF_HOST]
            _LOGGER.debug("User set Host to: %s", self.data[CONF_HOST])
            return await self.async_step_test_connection()

        schema = self.add_suggested_values_to_schema(
            CONFIG_HOST_SCHEMA, {CONF_HOST: self.data[CONF_HOST]}
        )
        return self.async_show_form(
            step_id="host",
            data_schema=schema,
            errors=self.errors,
            description_placeholders={CONF_HOST: self.data[CONF_HOST]},
        )

    async def async_step_create_entry(self, data: dict) -> ConfigFlowResult:
        """Create an config entry or update existing entry for reauth."""
        if self.reauth_entry:
            return self.async_update_reload_and_abort(
                self.reauth_entry,
                data_updates=data,
            )
        storage_dir = Path(self.hass.config.path(STORAGE_DIR, DOMAIN))
        try:
            await self.hass.async_add_executor_job(
                write_file,
                storage_dir,
                self.data[CONF_DESCRIPTION_FILENAME],
                self.appliances[self.unique_id]["device_description"],
            )
            await self.hass.async_add_executor_job(
                write_file,
                storage_dir,
                self.data[CONF_FEATURE_FILENAME],
                self.appliances[self.unique_id]["feature_mapping"],
            )
        except OSError as exc:
            _LOGGER.debug("write_file failed: %s", exc)
            return self.async_abort(reason="failed_to_write_profile_file")

        return self.async_create_entry(title=data[CONF_NAME], data=data)

    async def async_step_reauth(self, user_input: dict[str, Any]) -> ConfigFlowResult:
        """Reauth flow initialized."""
        _LOGGER.debug("Reauth flow initialized")
        self.reauth_entry = self.hass.config_entries.async_get_entry(self.context["entry_id"])
        self.data[CONF_HOST] = self.reauth_entry.data[CONF_HOST]
        self.data[CONF_DEVICE_ID] = self.reauth_entry.data[CONF_DEVICE_ID]
        return await self.async_step_upload()

    async def async_step_set_data(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm reauth dialog."""
        if self.unique_id not in self.appliances:
            return self.async_abort(reason="appliance_not_in_profile_file")

        appliance = self.appliances[self.unique_id]
        try:
            appliance_info = appliance["info"]

            if not self.reauth_entry:
                self.data[CONF_DEVICE_ID] = random.randbytes(4).hex()  # noqa: S311
                self.data[CONF_NAME] = f"{appliance_info['brand']} {appliance_info['type']}"
                self.data[CONF_DESCRIPTION_FILENAME] = (
                    self.data[CONF_DEVICE_ID] + "/DeviceDescription.xml"
                )
                self.data[CONF_FEATURE_FILENAME] = self.data[CONF_DEVICE_ID] + "/FeatureMapping.xml"

            self._set_encryption_keys(appliance_info)
        except (KeyError, ValueError):
            return self.async_abort(reason="invalid_profile_file")

        return await self.async_step_test_connection()

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the Appliance Host / IP-Address of an existing entry."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = 443 if entry.data.get(CONF_MODE) == "TLS" else 80
            try:
                _reader, writer = await wait_for(open_connection(host, port), timeout=10)
                writer.close()
                await writer.wait_closed()
            except (OSError, TimeoutError) as ex:
                _LOGGER.debug("Reconfigure: can't reach %s:%s: %s", host, port, ex)
                errors["base"] = "cannot_connect"
            else:
                # manual host: zeroconf discovery must not overwrite it again
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_HOST: host, CONF_MANUAL_HOST: True}
                )
        schema = self.add_suggested_values_to_schema(
            CONFIG_HOST_SCHEMA, {CONF_HOST: entry.data[CONF_HOST]}
        )
        return self.async_show_form(step_id="reconfigure", data_schema=schema, errors=errors)

    async def async_step_zeroconf(self, discovery_info: ZeroconfServiceInfo) -> FlowResult:
        try:
            _LOGGER.debug(
                "Discovered Appliance %s @ %s",
                discovery_info.properties["vib"],
                discovery_info.host,
            )
            config_entry = await self.async_set_unique_id(discovery_info.properties["id"])
            updates = None
            if (
                config_entry
                and not config_entry.data.get(CONF_MANUAL_HOST, False)
                and config_entry.source != SOURCE_IGNORE
                and config_entry.data.get(CONF_HOST, "")
                not in [str(address) for address in discovery_info.ip_addresses]
            ):
                updates = {CONF_HOST: str(discovery_info.ip_address)}
            self._abort_if_unique_id_configured(updates=updates)
            self.data[CONF_HOST] = str(discovery_info.ip_address)
            self.data[CONF_NAME] = (
                f"{discovery_info.properties['brand']} {discovery_info.properties['type']}"
            )

            self.context.update(
                {
                    "title_placeholders": {"name": discovery_info.name.split(".")[0]},
                }
            )

            return await self.async_step_upload()
        except KeyError:
            return self.async_abort(reason="invalid_discovery_info")
