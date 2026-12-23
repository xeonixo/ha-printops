"""Tests for setup and coordinator behavior."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.printops.const import DOMAIN


async def test_setup_entry(hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api) -> None:
    mock_api()
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]
    assert set(coordinator.data.printers) == {1}
    assert coordinator.data.statuses[1].state == "RUNNING"
    assert len(coordinator.data.pending_queue) == 2
    assert coordinator.data.plugs[0].name == "Printer plug"

    state = hass.states.get("sensor.x1c_state")
    assert state is not None
    assert state.state == "running"

    online = hass.states.get("binary_sensor.x1c_online")
    assert online is not None
    assert online.state == "on"

    printing = hass.states.get("binary_sensor.x1c_printing")
    assert printing.state == "on"

    progress = hass.states.get("sensor.x1c_progress")
    assert progress.state == "42.5"

    nozzle = hass.states.get("sensor.x1c_nozzle_temperature")
    assert nozzle.state == "219.5"

    queue = hass.states.get("sensor.printops_queue_pending")
    assert queue.state == "2"
    assert queue.attributes["printing"] == 1

    plug = hass.states.get("binary_sensor.printer_plug_power")
    assert plug is not None
    assert plug.state == "on"

    humidity = hass.states.get("sensor.x1c_ams_b_humidity")
    assert humidity is not None
    assert humidity.state == "12"

    ams_temp = hass.states.get("sensor.x1c_ams_b_temperature")
    assert ams_temp.state == "31.5"

    dry_time = hass.states.get("sensor.x1c_ams_b_drying_time_remaining")
    assert dry_time.state == "45"

    slot = hass.states.get("sensor.x1c_ams_b_slot_1")
    assert slot is not None
    assert slot.state == "PLA"
    assert slot.attributes["color"] == "#FF0000"

    slot_empty = hass.states.get("sensor.x1c_ams_b_slot_2")
    assert slot_empty.state == "empty"


async def test_unavailable_when_api_down(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api, monkeypatch
) -> None:
    from custom_components.printops.api import PrintOpsConnectionError

    mock_api()
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]

    async def _raise() -> None:
        raise PrintOpsConnectionError("down")

    monkeypatch.setattr(coordinator.client, "async_get_printers", _raise)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.x1c_state").state == "unavailable"
    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.x1c_state").state == "unavailable"


async def test_unload_entry(hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api) -> None:
    mock_api()
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    assert mock_config_entry.entry_id not in hass.data[DOMAIN]
