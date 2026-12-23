"""Tests for nozzle 2, external spools, cover image and HMS attributes."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.printops.const import DOMAIN

from .conftest import (
    COVER_BYTES,
    PRINTERS_DUAL_PAYLOAD,
    STATUS_DUAL_PAYLOAD,
    STATUS_PAYLOAD,
)


async def test_dual_nozzle_and_external_spools(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """Nozzle 2 sensors and external spool entities only exist when reported."""
    mock_api(
        printers_payload=PRINTERS_DUAL_PAYLOAD,
        status_payloads={1: STATUS_PAYLOAD, 2: STATUS_DUAL_PAYLOAD},
    )
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    # Single-nozzle printer without external spools: entities must not exist.
    assert hass.states.get("sensor.x1c_nozzle_2_temperature") is None
    assert hass.states.get("sensor.x1c_nozzle_2_target") is None
    assert hass.states.get("sensor.x1c_external_spool_1") is None

    # Dual-nozzle printer: nozzle 2 sensors exist and carry values.
    nozzle_2 = hass.states.get("sensor.x1e_nozzle_2_temperature")
    assert nozzle_2 is not None
    assert nozzle_2.state == "215.0"
    assert hass.states.get("sensor.x1e_nozzle_2_target").state == "220"

    # External spool (vt_tray) has the same attributes as an AMS slot.
    spool = hass.states.get("sensor.x1e_external_spool_1")
    assert spool is not None
    assert spool.state == "PETG"
    assert spool.attributes["color"] == "#FFFFFF"
    assert spool.attributes["remaining"] == 64
    assert spool.attributes["filament"] == "Bambu PETG HF"


async def test_external_spool_appears_later(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """An external spool reported on a later refresh gets its entity."""
    mock_api()
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.x1c_external_spool_1") is None

    mock_api(status_payload={**STATUS_PAYLOAD, "vt_tray": STATUS_DUAL_PAYLOAD["vt_tray"]})
    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    spool = hass.states.get("sensor.x1c_external_spool_1")
    assert spool is not None
    assert spool.state == "PETG"


async def test_slot_and_hms_attributes(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """AMS slots expose the filament name, HMS errors the full details."""
    mock_api()
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    slot = hass.states.get("sensor.x1c_ams_b_slot_1")
    assert slot.attributes["filament"] == "Bambu PLA Basic"

    hms = hass.states.get("sensor.x1c_hms_errors")
    assert hms.state == "1"
    assert hms.attributes["errors"][0]["code"] == "0x4000"
    assert hms.attributes["errors"][0]["description"] == "Filament runout"
    assert hms.attributes["errors"][0]["severity"] == 1
    assert hms.attributes["errors"][0]["full_code"] == "07FF020000004000"


def _get_entity(hass: HomeAssistant, entity_id: str):
    return next(e for e in hass.data["image"].entities if e.entity_id == entity_id)


async def test_cover_image(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """The cover image entity fetches through the API client."""
    mock_api()
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("image.x1c_cover_image")
    assert state is not None
    assert state.attributes["entity_picture"].startswith("/api/image_proxy")

    entity = _get_entity(hass, "image.x1c_cover_image")
    assert await entity.async_image() == COVER_BYTES


async def test_cover_image_timestamp_bumps_on_new_print(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """The image timestamp changes when a new print starts."""
    mock_api()
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    before = hass.states.get("image.x1c_cover_image").state

    mock_api(status_payload={**STATUS_PAYLOAD, "gcode_file": "plate_2.3mf", "subtask_name": "Benchy plate 2"})
    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    after = hass.states.get("image.x1c_cover_image").state
    assert after != before


async def test_cover_image_unchanged_for_same_print(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """The timestamp stays stable while the same print keeps running."""
    mock_api()
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    before = hass.states.get("image.x1c_cover_image").state

    mock_api(status_payload={**STATUS_PAYLOAD, "progress": 55.0})
    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert hass.states.get("image.x1c_cover_image").state == before


async def test_cover_image_unavailable_status_and_errors(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """Without status, or on API errors, the cover resolves to no image."""
    mock_api(cover_status=403)
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]
    entity = _get_entity(hass, "image.x1c_cover_image")

    # 403 → PrintOpsAuthError → no image
    assert await entity.async_image() is None

    # 404 → no cover for a printer without a running print
    mock_api(cover_status=404)
    assert await entity.async_image() is None

    # No status at all → no image
    coordinator.data.statuses.pop(1, None)
    entity._handle_coordinator_update()
    await hass.async_block_till_done()
    assert await entity.async_image() is None
