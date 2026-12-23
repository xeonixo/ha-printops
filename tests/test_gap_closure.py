"""Tests for the gap-closure release: status fields, control entities, events."""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.printops.const import DOMAIN
from custom_components.printops.models import PrinterStatus

from .conftest import (
    CAMERA_SNAPSHOT_BYTES,
    STATUS_PAYLOAD,
)


def _get_entity(hass: HomeAssistant, platform: str, entity_id: str):
    return hass.data[platform].get_entity(entity_id)


async def _setup(hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api) -> None:
    mock_api()
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()


async def test_new_status_entities(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """Status fields that were unparsed before get their entities."""
    await _setup(hass, mock_config_entry, mock_api)

    assert hass.states.get("sensor.x1c_next_pause").state == "30"
    assert hass.states.get("sensor.x1c_next_pause").attributes["layer"] == 200
    assert hass.states.get("sensor.x1c_printable_objects").state == "3"
    # No queue preheat pending — off (not unavailable: the printer is connected)
    assert hass.states.get("binary_sensor.x1c_preheating_next_job").state == "off"
    assert hass.states.get("binary_sensor.x1c_local_control_available").state == "on"
    assert hass.states.get("binary_sensor.x1c_ethernet").state == "off"
    assert hass.states.get("binary_sensor.x1c_camera_enabled").state == "on"
    assert hass.states.get("binary_sensor.x1c_camera_stream_active").state == "on"
    assert hass.states.get("sensor.x1c_nozzle_1").state == "stainless_steel"
    assert hass.states.get("sensor.x1c_nozzle_2").state == "stainless_steel"

    active_tray = hass.states.get("sensor.x1c_active_tray")
    assert active_tray.attributes["expected_tray"] == 5
    assert active_tray.attributes["previous_tray"] == 4

    current_print = hass.states.get("sensor.x1c_current_print")
    assert current_print.attributes["archive_id"] == 77
    assert current_print.attributes["plate_id"] == 1

    # The left auxiliary fan is not reported by this printer.
    assert hass.states.get("sensor.x1c_second_auxiliary_fan_speed").state == "unavailable"


async def test_stats_and_energy_sensors(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """Archive statistics and today's energy land on the hub device."""
    await _setup(hass, mock_config_entry, mock_api)

    assert hass.states.get("sensor.printops_total_prints").state == "42"
    assert hass.states.get("sensor.printops_total_prints").attributes["cancelled"] == 1
    assert hass.states.get("sensor.printops_successful_prints").state == "40"
    assert hass.states.get("sensor.printops_failed_prints").state == "2"
    assert hass.states.get("sensor.printops_total_print_time").state == "123.4"
    assert hass.states.get("sensor.printops_filament_used").state == "12.5"
    assert hass.states.get("sensor.printops_total_energy").state == "98.7"
    assert hass.states.get("sensor.printops_total_energy").attributes["cost"] == 30.5
    assert hass.states.get("sensor.printops_print_cost").state == "12.34"
    assert hass.states.get("sensor.printops_energy_today").state == "1.5"
    assert hass.states.get("sensor.printops_energy_today").attributes["cost"] == 0.45


async def test_camera_snapshot(hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api) -> None:
    """The camera snapshot image fetches JPEG bytes through the API client."""
    await _setup(hass, mock_config_entry, mock_api)

    state = hass.states.get("image.x1c_camera_snapshot")
    assert state is not None
    entity = _get_entity(hass, "image", "image.x1c_camera_snapshot")
    assert await entity.async_image() == CAMERA_SNAPSHOT_BYTES


async def test_control_buttons_numbers_fans(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """Buttons, temperature numbers, fans and selects act on the API."""
    await _setup(hass, mock_config_entry, mock_api)
    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]
    calls: list = []

    from custom_components.printops.api import PrintOpsAuthError

    # Control actions request a refresh; the mocked API is consumed, so keep
    # this test focused on the action dispatch by stubbing the refresh.
    refresh_calls: list = []

    async def _no_refresh():
        refresh_calls.append(1)

    coordinator.async_request_refresh = _no_refresh

    async def _fail(*args, **kwargs):
        raise PrintOpsAuthError("no")

    # Buttons exist and route to the client at press time
    for entity_id in (
        "button.x1c_pause_print",
        "button.x1c_resume_print",
        "button.x1c_stop_print",
        "button.x1c_clear_errors",
        "button.x1c_refresh_status",
        "button.x1c_connect_printer",
        "button.x1c_disconnect_printer",
    ):
        button = _get_entity(hass, "button", entity_id)
        assert button is not None

    calls.clear()
    coordinator.client.async_pause_print = _fail
    button = _get_entity(hass, "button", "button.x1c_pause_print")
    with pytest.raises(HomeAssistantError, match="rejected"):
        await button.async_press()

    # Temperature numbers
    bed_number = _get_entity(hass, "number", "number.x1c_bed_target")
    assert hass.states.get("number.x1c_nozzle_target").state == "220"
    assert hass.states.get("number.x1c_bed_target").state == "60"
    assert hass.states.get("number.x1c_chamber_target").state == "45"
    assert hass.states.get("number.x1c_nozzle_2_target") is None  # single-nozzle fixture

    number_calls: list = []
    original = coordinator.client.async_set_bed_temperature

    async def _spy_bed(pid, target):
        number_calls.append((pid, target))

    coordinator.client.async_set_bed_temperature = _spy_bed
    await bed_number.async_set_native_value(65)
    assert number_calls == [(1, 65)]

    coordinator.client.async_set_bed_temperature = _fail
    with pytest.raises(HomeAssistantError, match="rejected"):
        await bed_number.async_set_native_value(65)

    # Fans: part, aux and chamber exist; aux2 does not on this printer
    assert hass.states.get("fan.x1c_part_fan").attributes["percentage"] == 60
    assert hass.states.get("fan.x1c_auxiliary_fan").attributes["percentage"] == 40
    assert hass.states.get("fan.x1c_chamber_fan").attributes["percentage"] == 30
    assert hass.states.get("fan.x1c_second_auxiliary_fan") is None

    fan_calls: list = []
    coordinator.client.async_set_fan_speed = _spy_bed  # placeholder, replaced below

    async def _spy_fan(pid, fan, speed):
        fan_calls.append((pid, fan, speed))

    coordinator.client.async_set_fan_speed = _spy_fan
    fan = _get_entity(hass, "fan", "fan.x1c_part_fan")
    await fan.async_set_percentage(75)
    assert fan_calls == [(1, "part", 75)]

    # Selects: extruder and airduct mode
    assert hass.states.get("select.x1c_active_nozzle").state == "left"
    assert hass.states.get("select.x1c_airduct_mode").state == "cooling"

    coordinator.client.async_set_fan_speed = original
    select_calls: list = []

    async def _spy_extruder(pid, extruder):
        select_calls.append((pid, extruder))

    coordinator.client.async_select_extruder = _spy_extruder
    extruder_select = _get_entity(hass, "select", "select.x1c_active_nozzle")
    await extruder_select.async_select_option("right")
    assert select_calls == [(1, 0)]
    with pytest.raises(ServiceValidationError):
        await extruder_select.async_select_option("middle")

    # AMS filament backup switch
    assert hass.states.get("switch.x1c_ams_filament_backup").state == "on"
    backup_calls: list = []

    async def _spy_backup(pid, enabled):
        backup_calls.append((pid, enabled))

    coordinator.client.async_set_ams_backup = _spy_backup
    backup_switch = _get_entity(hass, "switch", "switch.x1c_ams_filament_backup")
    await backup_switch.async_turn_off()
    assert backup_calls == [(1, False)]


async def test_ams_and_skip_services(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """AMS load/unload and skip-objects services."""
    await _setup(hass, mock_config_entry, mock_api)
    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]

    load_calls: list = []
    unload_calls: list = []
    skip_calls: list = []

    async def _spy_load(pid, tray_id):
        load_calls.append((pid, tray_id))

    async def _spy_unload(pid, tray_id=None):
        unload_calls.append((pid, tray_id))

    async def _spy_skip(pid, object_ids):
        skip_calls.append((pid, list(object_ids)))

    async def _spy_unload_all(pid, ams_id):
        skip_calls.append(("unload_all", pid, ams_id))

    coordinator.client.async_ams_load = _spy_load
    coordinator.client.async_ams_unload = _spy_unload
    coordinator.client.async_skip_objects = _spy_skip
    coordinator.client.async_ams_unload_all = _spy_unload_all

    async def _no_refresh():
        pass

    coordinator.async_request_refresh = _no_refresh

    device_reg = dr.async_get(hass)
    printer_device = device_reg.async_get_device(identifiers={(DOMAIN, "00M09A3B2C00123")})
    ams_device = device_reg.async_get_device(identifiers={(DOMAIN, "00M09A3B2C00123_ams_1")})

    await hass.services.async_call(
        DOMAIN, "ams_load", {"device_id": printer_device.id, "tray_id": 4}, blocking=True
    )
    await hass.services.async_call(DOMAIN, "ams_unload", {"device_id": printer_device.id}, blocking=True)
    await hass.services.async_call(
        DOMAIN, "skip_objects", {"device_id": printer_device.id, "object_ids": [1, 2]}, blocking=True
    )
    await hass.services.async_call(DOMAIN, "ams_unload_all", {"device_id": ams_device.id}, blocking=True)
    await hass.async_block_till_done()

    assert load_calls == [(1, 4)]
    assert unload_calls == [(1, None)]
    assert skip_calls == [(1, [1, 2]), ("unload_all", 1, 1)]


async def test_print_and_transition_events(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """print_start/print_complete WS events and transition-derived events fire."""
    from custom_components.printops.ws import PrintOpsWebSocket

    await _setup(hass, mock_config_entry, mock_api)
    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]
    ws = PrintOpsWebSocket(hass, coordinator)

    ws._handle_message({"type": "print_start", "printer_id": 1, "data": {"filename": "benchy.3mf"}})
    await hass.async_block_till_done()
    started = hass.states.get("event.x1c_print_started")
    assert started.attributes["event_type"] == "print_started"
    assert started.attributes["filename"] == "benchy.3mf"

    ws._handle_message(
        {"type": "print_complete", "printer_id": 1, "data": {"status": "failed", "filename": "benchy.3mf"}}
    )
    await hass.async_block_till_done()
    assert hass.states.get("event.x1c_print_failed").attributes["event_type"] == "print_failed"

    ws._handle_message(
        {"type": "print_complete", "printer_id": 1, "data": {"status": "completed", "filename": "benchy.3mf"}}
    )
    await hass.async_block_till_done()
    assert hass.states.get("event.x1c_print_completed").attributes["event_type"] == "print_completed"

    # A new HMS error (poll transition) fires printer_error.
    second_error = {"code": "0x1", "attr": 1, "module": 1, "severity": 2, "description": "X", "full_code": "01"}
    errored = {**STATUS_PAYLOAD, "hms_errors": [*STATUS_PAYLOAD["hms_errors"], second_error]}
    mock_api(status_payload=errored)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("event.x1c_printer_error").attributes["event_type"] == "printer_error"

    # An AMS slot dropping below 20% fires filament_low.
    low_ams = {**STATUS_PAYLOAD, "ams": [{**STATUS_PAYLOAD["ams"][0], "tray": [
        {**STATUS_PAYLOAD["ams"][0]["tray"][0], "remain": 10},
        STATUS_PAYLOAD["ams"][0]["tray"][1],
    ]}]}
    mock_api(status_payload=low_ams)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    low = hass.states.get("event.x1c_filament_low")
    assert low.attributes["event_type"] == "filament_low"
    assert low.attributes["remaining"] == 10


async def test_api_error_paths(hass: HomeAssistant) -> None:
    """Auth and connection failures map to typed client errors."""
    import aiohttp
    from aioresponses import aioresponses
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    from custom_components.printops.api import PrintOpsAuthError, PrintOpsClient, PrintOpsConnectionError

    from .conftest import API, BASE_URL

    client = PrintOpsClient(async_get_clientsession(hass), BASE_URL, "bb_test")
    with aioresponses() as mocked:
        mocked.post(f"{API}/printers/1/hms/clear", status=403)
        with pytest.raises(PrintOpsAuthError):
            await client.async_clear_hms_errors(1)

        mocked.post(f"{API}/smart-plugs/5/control", status=403, payload={})
        with pytest.raises(PrintOpsAuthError):
            await client.async_control_plug(5, "on")

        mocked.post(f"{API}/printers/1/fan-speed?fan=part&speed=50", status=403)
        with pytest.raises(PrintOpsAuthError):
            await client.async_set_fan_speed(1, "part", 50)

        mocked.get(f"{API}/printers/1/status", exception=aiohttp.ClientConnectionError("down"))
        with pytest.raises(PrintOpsConnectionError):
            await client.async_get_printer_status(1)

        mocked.get(f"{API}/printers/1/camera/snapshot", status=404)
        assert await client.async_get_camera_snapshot(1) is None


async def test_camera_snapshot_disabled(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """Without an enabled camera the snapshot resolves to no image."""
    await _setup(hass, mock_config_entry, mock_api)
    entity = _get_entity(hass, "image", "image.x1c_camera_snapshot")

    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]
    coordinator.data.statuses[1] = PrinterStatus.from_api(
        {**STATUS_PAYLOAD, "ipcam": False}
    )
    assert await entity.async_image() is None
