"""Tests for the PrintOps config flow."""

from __future__ import annotations

import aiohttp
from aioresponses import aioresponses
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.printops.const import CONF_API_KEY, CONF_URL, DOMAIN

from .conftest import API, BASE_URL


async def test_user_flow_success(hass: HomeAssistant, mock_api) -> None:
    import asyncio

    mock_api()
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data={CONF_URL: BASE_URL, CONF_API_KEY: "bb_test"}
    )
    assert result["type"] == "create_entry"
    assert result["title"] == "PrintOps (printops.local:8080)"
    assert result["data"] == {CONF_URL: BASE_URL, CONF_API_KEY: "bb_test"}
    # The flow auto-schedules entry setup; let it finish cleanly.
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, "printops.local:8080")
    assert entry is not None
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()

    await asyncio.sleep(0.2)


async def test_user_flow_cannot_connect(hass: HomeAssistant) -> None:
    with aioresponses() as mocked:
        mocked.get(
            f"{API}/system/health",
            exception=aiohttp.ClientConnectionError("refused"),
        )
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": SOURCE_USER},
            data={CONF_URL: BASE_URL, CONF_API_KEY: "bb_test"},
        )
    assert result["type"] == "form"
    assert result["errors"] == {"base": "cannot_connect"}


async def test_user_flow_invalid_auth(hass: HomeAssistant) -> None:
    with aioresponses() as mocked:
        mocked.get(f"{API}/system/health", status=401)
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": SOURCE_USER},
            data={CONF_URL: BASE_URL, CONF_API_KEY: "bb_bad"},
        )
    assert result["type"] == "form"
    assert result["errors"] == {"base": "invalid_auth"}


async def test_user_flow_duplicate(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    mock_api()
    mock_config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data={CONF_URL: BASE_URL, CONF_API_KEY: "bb_test"}
    )
    assert result["type"] == "abort"
    assert result["reason"] == "already_configured"


async def test_options_flow(hass: HomeAssistant, mock_config_entry: MockConfigEntry) -> None:
    mock_config_entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(mock_config_entry.entry_id)
    assert result["type"] == "form"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={"scan_interval": 60}
    )
    assert result["type"] == "create_entry"
    assert result["data"] == {"scan_interval": 60}
