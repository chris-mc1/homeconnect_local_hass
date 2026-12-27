"""Test for config flow zeroconf discovery."""

from __future__ import annotations

from copy import copy
from ipaddress import ip_address
from typing import TYPE_CHECKING
from unittest.mock import ANY, AsyncMock, Mock
from uuid import uuid4

import pytest
from custom_components.homeconnect_ws import config_flow
from custom_components.homeconnect_ws.const import (
    CONF_AES_IV,
    CONF_APPLIANCE_INFO,
    CONF_DESCRIPTION_FILENAME,
    CONF_FEATURE_FILENAME,
    CONF_FILE,
    CONF_MANUAL_HOST,
    CONF_PSK,
    DOMAIN,
)
from homeassistant.config_entries import SOURCE_IGNORE, SOURCE_ZEROCONF, ConfigEntryState
from homeassistant.const import CONF_DESCRIPTION, CONF_DEVICE_ID, CONF_HOST, CONF_NAME
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
from pytest_homeassistant.common import MockConfigEntry

from .const import MOCK_APPLIANCE_INFO, MOCK_TLS_DEVICE_ID, MOCK_TLS_DEVICE_INFO
from .const import MOCK_CONFIG_DATA_1 as MOCK_CONFIG_DATA

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from homeassistant.core import HomeAssistant
    from homeconnect_websocket.testutils import MockAppliance

MOCK_ZEROCONF_DATA = ZeroconfServiceInfo(
    ip_address=ip_address("127.0.0.2"),
    ip_addresses=[ip_address("127.0.0.2")],
    hostname=f"test_brand-test_tls-{MOCK_TLS_DEVICE_ID}.local.",
    name="Test_TLS Test_Brand Test_vib._homeconnect._tcp.local.",
    port=443,
    properties={
        "txtvers": "2",
        "vers": "5.4-3.11.4.1",
        "id": MOCK_TLS_DEVICE_ID,
        "mac": "000000000001",
        "brand": "Test_Brand",
        "type": "Test_TLS",
        "vib": "Test_vib",
        "info": None,
        "tls": "true",
    },
    type="_homeconnect._tcp.local.",
)

UPLOADED_FILE = str(uuid4())


def _discovery(
    monkeypatch: pytest.MonkeyPatch, addresses: list[str], sources: list[str]
) -> ZeroconfServiceInfo:
    """Simulate an announcement and Home Assistant's enabled source addresses."""
    monkeypatch.setattr(
        "homeassistant.components.network.async_get_enabled_source_ips",
        AsyncMock(return_value=[ip_address(addr) for addr in sources]),
    )
    discovery = copy(MOCK_ZEROCONF_DATA)
    discovery.ip_addresses = [ip_address(addr) for addr in addresses]
    discovery.ip_address = discovery.ip_addresses[0]
    return discovery


@pytest.mark.parametrize(
    ("addresses", "sources", "expected"),
    [
        (["127.0.0.2"], ["192.0.2.1"], "127.0.0.2"),
        (["2001:db8::2", "192.0.2.2"], ["192.0.2.1"], "192.0.2.2"),
        (["2001:db8::2", "192.0.2.2"], ["2001:db8::1"], "2001:db8::2"),
        (["2001:db8::2"], ["2001:db8::1"], "2001:db8::2"),
    ],
)
async def test_zeroconf_init(
    hass: HomeAssistant,
    mock_process_profile_file: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    mock_setup_entry: AsyncMock,
    mock_write_file: MagicMock,
    mock_parse_device_description: Mock,
    patch_create_appliance: Mock,
    addresses: list[str],
    sources: list[str],
    expected: str,
) -> None:
    """Test setup from zeroconf discovery."""
    randbytes = Mock()
    randbytes.return_value = bytes.fromhex("01020304")
    monkeypatch.setattr(config_flow.random, "randbytes", randbytes)

    discovery = _discovery(monkeypatch, addresses, sources)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=discovery
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "upload"
    assert not result["errors"]

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_FILE: UPLOADED_FILE,
        },
    )
    patch_create_appliance.assert_called_once_with(
        description=mock_parse_device_description.return_value,
        host=expected,
        app_id="01020304",
        psk64=MOCK_TLS_DEVICE_INFO["key"],
        iv64=None,
        connection_callback=ANY,
    )

    appliance: MockAppliance = patch_create_appliance.return_value
    appliance.session._connect.assert_awaited_once()
    appliance.session._close.assert_awaited_once()
    mock_parse_device_description.assert_called_once_with(
        b"TLS_DeviceDescription",
        b"TLS_FeatureMapping",
    )
    mock_process_profile_file.assert_called_once_with(ANY, UPLOADED_FILE)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Test_Brand Test_TLS"
    assert result["data"][CONF_DESCRIPTION_FILENAME] == "01020304/DeviceDescription.xml"
    assert result["data"][CONF_FEATURE_FILENAME] == "01020304/FeatureMapping.xml"
    assert result["data"][CONF_HOST] == expected
    assert result["data"][CONF_PSK] == MOCK_TLS_DEVICE_INFO["key"]
    assert CONF_AES_IV not in result["data"]
    assert result["data"][CONF_NAME] == "Test_Brand Test_TLS"
    assert result["data"][CONF_DEVICE_ID] == "01020304"
    assert result["data"][CONF_APPLIANCE_INFO] == MOCK_APPLIANCE_INFO

    mock_write_file.assert_any_call(
        ANY,
        "01020304/DeviceDescription.xml",
        b"TLS_DeviceDescription",
    )

    mock_write_file.assert_any_call(
        ANY,
        "01020304/FeatureMapping.xml",
        b"TLS_FeatureMapping",
    )
    mock_setup_entry.assert_awaited_once()


async def test_zeroconf_duplicate_entry(
    hass: HomeAssistant,
    mock_setup_entry: AsyncMock,
) -> None:
    """Test zeroconf discovered duplicate entry."""
    mock_config = MockConfigEntry(
        domain=DOMAIN,
        data=MOCK_CONFIG_DATA,
        unique_id=MOCK_TLS_DEVICE_ID,
    )
    mock_config.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=MOCK_ZEROCONF_DATA
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    mock_setup_entry.assert_not_awaited()


async def test_zeroconf_update_host(
    hass: HomeAssistant,
    mock_setup_entry: AsyncMock,
) -> None:
    """Test updating host from zeroconf discovery."""
    mock_config = MockConfigEntry(
        domain=DOMAIN,
        data=MOCK_CONFIG_DATA,
        unique_id=MOCK_TLS_DEVICE_ID,
    )
    mock_config.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=MOCK_ZEROCONF_DATA
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert mock_config.data[CONF_HOST] == "127.0.0.2"
    mock_setup_entry.assert_not_awaited()


@pytest.mark.parametrize(
    ("addresses", "sources", "expected"),
    [
        (["2001:db8::2"], ["192.0.2.1"], "1.2.3.4"),
        (["2001:db8::2"], ["fe80::1"], "1.2.3.4"),
        (["2001:db8::2"], ["::1"], "1.2.3.4"),
        (["2001:db8::2"], ["2001:db8::1"], "2001:db8::2"),
        (
            ["2001:db8::2", "169.254.1.1", str(ip_address(0)), "192.0.2.2"],
            ["192.0.2.1"],
            "192.0.2.2",
        ),
        (["2001:db8::2", "192.0.2.2"], ["192.0.2.1", "2001:db8::1"], "192.0.2.2"),
    ],
)
async def test_zeroconf_ipv6_first(
    hass: HomeAssistant,
    mock_setup_entry: AsyncMock,
    monkeypatch: pytest.MonkeyPatch,
    addresses: list[str],
    sources: list[str],
    expected: str,
) -> None:
    """Only switch from IPv4 to IPv6 when there is a usable IPv6 source."""
    entry = MockConfigEntry(domain=DOMAIN, data=MOCK_CONFIG_DATA, unique_id=MOCK_TLS_DEVICE_ID)
    entry.add_to_hass(hass)
    discovery = _discovery(monkeypatch, addresses, sources)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=discovery
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.data[CONF_HOST] == expected
    mock_setup_entry.assert_not_awaited()


async def test_zeroconf_keeps_connected_ipv4(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An incomplete IPv6-only announcement must not disturb a working connection."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=MOCK_CONFIG_DATA,
        unique_id=MOCK_TLS_DEVICE_ID,
        state=ConfigEntryState.LOADED,
    )
    entry.runtime_data = Mock()
    entry.runtime_data.coordinator.connected = True
    entry.add_to_hass(hass)
    discovery = _discovery(monkeypatch, ["2001:db8::2"], ["192.0.2.1", "2001:db8::1"])

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=discovery
    )

    assert result["reason"] == "already_configured"
    assert entry.data[CONF_HOST] == "1.2.3.4"


async def test_zeroconf_update_manual_host(
    hass: HomeAssistant,
    mock_setup_entry: AsyncMock,
) -> None:
    """Test updating host from zeroconf discovery when manual host is set."""
    mock_config = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_DESCRIPTION: "description",
            CONF_HOST: "1.2.3.4",
            CONF_PSK: "PSK_KEY",
            CONF_AES_IV: "AES_IV",
            CONF_DEVICE_ID: "Test_Device_ID",
            CONF_NAME: "Fake_Brand HomeAppliance",
            CONF_MANUAL_HOST: True,
        },
        unique_id=MOCK_TLS_DEVICE_ID,
    )
    mock_config.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=MOCK_ZEROCONF_DATA
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert mock_config.data[CONF_HOST] == "1.2.3.4"
    mock_setup_entry.assert_not_awaited()


async def test_zeroconf_invalid_discovery_info(
    hass: HomeAssistant,
    mock_setup_entry: AsyncMock,
) -> None:
    """Test zeroconf with invalid_discovery_info."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_ZEROCONF},
        data=ZeroconfServiceInfo(
            ip_address=ip_address("127.0.0.2"),
            ip_addresses=[ip_address("127.0.0.2")],
            hostname=f"test_brand-test_tls-{MOCK_TLS_DEVICE_ID}.local.",
            name="Test_TLS Test_Brand Test_vib._homeconnect._tcp.local.",
            port=443,
            properties={},
            type="_homeconnect._tcp.local.",
        ),
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "invalid_discovery_info"
    mock_setup_entry.assert_not_awaited()


async def test_zeroconf_update_multiple_addresses(
    hass: HomeAssistant,
    mock_setup_entry: AsyncMock,
) -> None:
    """Test updating host from zeroconf discovery."""
    mock_config = MockConfigEntry(
        domain=DOMAIN,
        data=MOCK_CONFIG_DATA,
        unique_id=MOCK_TLS_DEVICE_ID,
    )
    mock_config.add_to_hass(hass)
    zeroconf_data = copy(MOCK_ZEROCONF_DATA)
    zeroconf_data.ip_address = ip_address("fe80::1")
    zeroconf_data.ip_addresses = [ip_address("1.2.3.4"), ip_address("fe80::1")]
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=zeroconf_data
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert mock_config.data[CONF_HOST] == "1.2.3.4"
    mock_setup_entry.assert_not_awaited()


async def test_zeroconf_update_ignored(
    hass: HomeAssistant,
    mock_setup_entry: AsyncMock,
) -> None:
    """Test updating host on ignored entry."""
    mock_config = MockConfigEntry(
        domain=DOMAIN,
        unique_id=MOCK_TLS_DEVICE_ID,
        source=SOURCE_IGNORE,
    )
    mock_config.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=MOCK_ZEROCONF_DATA
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert mock_config.data == {}
    mock_setup_entry.assert_not_awaited()
