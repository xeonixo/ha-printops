"""Tests for the code-audit fixes: WS data, robustness, validation."""

from __future__ import annotations

import pytest
import voluptuous as vol
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.printops.const import DOMAIN
from custom_components.printops.ws import PrintOpsWebSocket

from .conftest import API, STATUS_PAYLOAD


async def _setup(hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api) -> None:
    mock_api()
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()


async def test_ws_push_preserves_slow_data(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """A WebSocket status push must not drop the slow-cadence data."""
    await _setup(hass, mock_config_entry, mock_api)
    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]
    assert coordinator.data.last_prints  # loaded on the first refresh

    ws = PrintOpsWebSocket(hass, coordinator)
    ws._handle_message(
        {"type": "printer_status", "printer_id": 1, "data": {**STATUS_PAYLOAD, "progress": 50.0}}
    )
    await hass.async_block_till_done()

    assert coordinator.data.statuses[1].progress == 50.0
    # Everything the poll cycle keeps must survive the push.
    assert coordinator.data.last_prints == hass.data[DOMAIN][mock_config_entry.entry_id].data.last_prints
    assert coordinator.data.stats is not None
    assert coordinator.data.energy_today is not None
    assert coordinator.data.firmware


def test_status_from_api_tolerates_keyless_ams() -> None:
    """A malformed AMS unit (no id) parses instead of killing the WS task."""
    from custom_components.printops.models import PrinterStatus

    status = PrinterStatus.from_api({**STATUS_PAYLOAD, "ams": [{"humidity": 1}]})
    assert status.ams[0].id == 0
    assert status.ams[0].humidity == 1


async def test_ws_token_missing_raises_typed_error(hass: HomeAssistant) -> None:
    """A 200 response without a token raises PrintOpsError, not KeyError."""
    from aioresponses import aioresponses
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    from custom_components.printops.api import PrintOpsClient, PrintOpsError

    client = PrintOpsClient(async_get_clientsession(hass), "http://printops.local:8080", "bb_test")
    with aioresponses() as mocked:
        mocked.post(f"{API}/auth/ws-token", payload={"detail": "no token here"})
        with pytest.raises(PrintOpsError):
            await client.async_get_ws_token()


async def test_malformed_printer_record_skipped(hass: HomeAssistant) -> None:
    """One bad printer record does not fail the whole list."""
    from aioresponses import aioresponses
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    from custom_components.printops.api import PrintOpsClient

    client = PrintOpsClient(async_get_clientsession(hass), "http://printops.local:8080", "bb_test")
    with aioresponses() as mocked:
        mocked.get(
            f"{API}/printers/",
            payload=[{"name": "no id"}, {"id": 2, "name": "X1C", "serial_number": "SN2"}],
        )
        printers = await client.async_get_printers()
    assert [p.id for p in printers] == [2]


async def test_config_flow_rejects_wrong_scheme(hass: HomeAssistant) -> None:
    """A non-http(s) URL shows a clear error instead of an unknown failure."""
    from unittest.mock import patch

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}, data={"url": "ftp://printops.local", "api_key": "bb_test"}
    )
    assert result["errors"] == {"base": "invalid_scheme"}

    with patch("custom_components.printops.config_flow.PrintOpsClient.async_health") as health:
        health.return_value = {"status": "ok"}
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": "user"},
            data={"url": "http://printops2.local:8080", "api_key": "bb_test"},
        )
    assert result["type"] == "create_entry"


async def test_service_schema_validation(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """Schemas reject malformed targets and out-of-range tray ids."""
    from homeassistant.helpers import device_registry as dr

    await _setup(hass, mock_config_entry, mock_api)
    dev_reg = dr.async_get(hass)
    printer_device = next(
        d
        for d in dr.async_entries_for_config_entry(dev_reg, mock_config_entry.entry_id)
        if d.identifiers and not next(iter(d.identifiers))[1].startswith(
            f"{mock_config_entry.entry_id}_plug"
        )
    )

    with pytest.raises((ServiceValidationError, vol.Invalid)):
        await hass.services.async_call(
            DOMAIN,
            "pause_print",
            {"device_id": ["not-a-string"]},
            blocking=True,
        )
    with pytest.raises((ServiceValidationError, vol.Invalid)):
        await hass.services.async_call(
            DOMAIN,
            "ams_load",
            {"device_id": printer_device.id, "tray_id": 999},
            blocking=True,
        )
