"""Tests for 0.5.1: camera, last print, tray attributes, firmware update entity."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.printops.const import DOMAIN

from .conftest import CAMERA_SNAPSHOT_BYTES


def _get_entity(hass: HomeAssistant, platform: str, entity_id: str):
    return hass.data[platform].get_entity(entity_id)


async def _setup(hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api) -> None:
    mock_api()
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()


async def test_ams_tray_attributes(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """Slot and spool sensors expose the RFID and identification fields."""
    await _setup(hass, mock_config_entry, mock_api)

    slot = hass.states.get("sensor.x1c_ams_b_slot_1")
    assert slot is not None
    attrs = slot.attributes
    assert attrs["filament"] == "Bambu PLA Basic"
    assert attrs["filament_id"] == "A00-Y2"
    assert attrs["preset_id"] == "GFA00"
    assert attrs["tag_uid"] == "04A1B2C3D4"
    assert attrs["tray_uuid"] == "a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6"
    assert attrs["nozzle_temp_min"] == 190
    assert attrs["nozzle_temp_max"] == 240
    assert attrs["drying_temp"] == 55
    assert attrs["drying_time"] == 12
    assert attrs["tray_state"] == 11

    empty = hass.states.get("sensor.x1c_ams_b_slot_2").attributes
    assert empty["color"] is None
    assert "tag_uid" not in empty
    assert "nozzle_temp_min" not in empty


async def test_last_print_sensor(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """One sensor per printer with the most recent completed print."""
    await _setup(hass, mock_config_entry, mock_api)

    state = hass.states.get("sensor.x1c_last_print")
    assert state is not None
    assert state.state == "Benchy"
    assert state.attributes["archive_id"] == 77
    assert state.attributes["run_id"] == 88
    assert state.attributes["filename"] == "benchy.3mf"
    assert state.attributes["completed_at"] == "2026-12-22T18:30:00"
    assert state.attributes["prints"] == 42


async def test_camera_entity(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """The camera entity serves snapshot stills from PrintOps."""
    await _setup(hass, mock_config_entry, mock_api)
    entity = _get_entity(hass, "camera", "camera.x1c_camera")
    assert entity is not None
    assert entity.is_on
    image = await entity.async_camera_image()
    assert image == CAMERA_SNAPSHOT_BYTES


async def test_camera_mjpeg_proxy(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_api,
    aiohttp_server,
    socket_enabled,
) -> None:
    """The camera proxy streams PrintOps' MJPEG stream through HA."""
    from aiohttp import web
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    await _setup(hass, mock_config_entry, mock_api)
    entity = _get_entity(hass, "camera", "camera.x1c_camera")

    async def stream_handler(request: web.Request) -> web.StreamResponse:
        stream = await entity.handle_async_mjpeg_stream(request)
        assert stream is not None
        return stream

    app = web.Application()
    app.router.add_get("/", stream_handler)
    server = await aiohttp_server(app)

    session = async_get_clientsession(hass)
    async with session.get(f"http://{server.host}:{server.port}/") as resp:
        assert resp.status == 200
        assert resp.content_type == "multipart/x-mixed-replace"
        assert resp.headers.get("Content-Type", "").startswith("multipart/x-mixed-replace")
        body = await resp.read()
    assert b"frame-data" in body


async def test_camera_disabled_no_stream(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """A camera-less printer yields no image and no stream."""
    from custom_components.printops.models import PrinterStatus

    from .conftest import STATUS_PAYLOAD

    await _setup(hass, mock_config_entry, mock_api)
    entity = _get_entity(hass, "camera", "camera.x1c_camera")

    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]
    coordinator.data.statuses[1] = PrinterStatus.from_api(
        {**STATUS_PAYLOAD, "ipcam": False}
    )
    assert not entity.is_on
    assert await entity.async_camera_image() is None


async def test_firmware_update_entity(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """The update entity shows the version gap without an install action."""
    await _setup(hass, mock_config_entry, mock_api)

    state = hass.states.get("update.x1c_firmware")
    assert state is not None
    assert state.attributes["latest_version"] == "01.10.00.00"
    assert state.attributes["installed_version"] == "01.09.00.00"
    assert state.state == "on"

    entity_registry = er.async_get(hass)
    entry = entity_registry.async_get("update.x1c_firmware")
    assert entry is not None
    update_entity = _get_entity(hass, "update", "update.x1c_firmware")
    # info-only: PrintOps' firmware upload is admin-only, so no install action
    assert not update_entity.supported_features
