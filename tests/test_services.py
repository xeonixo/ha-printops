"""Tests for the PrintOps services and the chamber light switch."""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.printops.const import DOMAIN

from .conftest import PRINTERS_PAYLOAD


async def _setup_with_device(hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api) -> str:
    mock_api()
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    dev_reg = dr.async_get(hass)
    device = dev_reg.async_get_or_create(
        config_entry_id=mock_config_entry.entry_id,
        identifiers={(DOMAIN, PRINTERS_PAYLOAD[0]["serial_number"])},
        name="X1C",
    )
    return device.id


async def test_pause_print_service(hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api) -> None:
    device_id = await _setup_with_device(hass, mock_config_entry, mock_api)
    await hass.services.async_call(DOMAIN, "pause_print", {"device_id": device_id}, blocking=True)
    coordinator = mock_config_entry.runtime_data
    assert coordinator.client is not None
    state = hass.states.get("sensor.x1c_state")
    assert state is not None


async def test_set_chamber_light_service(hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api) -> None:
    device_id = await _setup_with_device(hass, mock_config_entry, mock_api)
    await hass.services.async_call(DOMAIN, "set_chamber_light", {"device_id": device_id, "state": True}, blocking=True)


async def test_set_print_speed_service(hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api) -> None:
    device_id = await _setup_with_device(hass, mock_config_entry, mock_api)
    await hass.services.async_call(DOMAIN, "set_print_speed", {"device_id": device_id, "mode": 3}, blocking=True)
    import voluptuous as vol

    with pytest.raises((ServiceValidationError, vol.Invalid)):
        await hass.services.async_call(DOMAIN, "set_print_speed", {"device_id": device_id, "mode": 9}, blocking=True)


async def test_start_and_cancel_queue_item(hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api) -> None:
    await _setup_with_device(hass, mock_config_entry, mock_api)
    await hass.services.async_call(
        DOMAIN, "start_queue_item", {"item_id": 11, "skip_filament_check": True}, blocking=True
    )
    await hass.services.async_call(DOMAIN, "cancel_queue_item", {"item_id": 11}, blocking=True)


async def test_invalid_target_raises(hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api) -> None:
    await _setup_with_device(hass, mock_config_entry, mock_api)
    dev_reg = dr.async_get(hass)
    other = dev_reg.async_get_or_create(
        config_entry_id=mock_config_entry.entry_id,
        identifiers={("other", "xyz")},
        name="Other",
    )
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "pause_print", {"device_id": other.id}, blocking=True)


async def test_chamber_light_switch(hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api) -> None:
    await _setup_with_device(hass, mock_config_entry, mock_api)
    state = hass.states.get("switch.x1c_chamber_light")
    assert state is not None
    assert state.state == "on"  # fixture has chamber_light: True

    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.x1c_chamber_light"}, blocking=True)
