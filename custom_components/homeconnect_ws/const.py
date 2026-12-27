"""Constants."""

from __future__ import annotations

from typing import Final

from homeassistant.const import Platform

DOMAIN: Final = "homeconnect_ws"
PLATFORMS: Final = [
    Platform.BINARY_SENSOR,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.SELECT,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.LIGHT,
    Platform.FAN,
    Platform.EVENT,
]

CONF_PSK: Final = "psk"
CONF_AES_IV: Final = "aes_iv"
CONF_FILE: Final = "file"
CONF_MANUAL_HOST: Final = "manual_host"
CONF_DESCRIPTION_FILENAME: Final = "description_filename"
CONF_FEATURE_FILENAME: Final = "feature_filename"
CONF_APPLIANCE_INFO: Final = "appliance_info"
CONF_DEV_OVERRIDE_HOST: Final = "override_host"
CONF_DEV_OVERRIDE_PSK: Final = "override_psk"

MAX_RECONECT_TIME: Final = 300
INITIAL_RECONNECT_DELAY: Final = 5
MAX_RECONNECT_DELAY: Final = 300

SERVICE_START_PROGRAM: Final = "start_program"
SERVICE_SET_START_IN: Final = "set_start_in"
SERVICE_SET_FINISH_IN: Final = "set_finish_in"
SERVICE_ACKNOWLEDGE_EVENT: Final = "acknowledge_event"
SERVICE_REJECT_EVENT: Final = "reject_event"
