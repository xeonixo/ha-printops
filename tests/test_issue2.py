"""Tests for issue #2: dynamic AMS discovery, disconnected printers,
unique id migration, AMS devices, queue instance selection and via_device."""

from __future__ import annotations

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.printops.const import DOMAIN

from .conftest import (
    BASE_URL,
    BASE_URL_2,
    PRINTERS_SECOND_PAYLOAD,
    STATUS_DISCONNECTED_PAYLOAD,
    STATUS_PAYLOAD,
    STATUS_SECOND_PAYLOAD,
)


async def test_ams_entities_appear_when_ams_connects_later(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """AMS and slot entities are created when the AMS shows up on a later refresh."""
    mock_api(status_payload={**STATUS_PAYLOAD, "ams": []})
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.x1c_ams_b_humidity") is None

    mock_api(status_payload=STATUS_PAYLOAD)
    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert hass.states.get("sensor.x1c_ams_b_humidity").state == "12"
    assert hass.states.get("sensor.x1c_ams_b_slot_1").state == "PLA"


async def test_disconnected_printer_entities_unavailable(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """Everything but the online binary sensor goes unavailable when disconnected."""
    mock_api(status_payload=STATUS_DISCONNECTED_PAYLOAD)
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    # PrintOps still serves the last status with connected: false —
    # the integration must not present it as live data.
    online = hass.states.get("binary_sensor.x1c_online")
    assert online.state == "off"

    for entity_id in (
        "sensor.x1c_state",
        "sensor.x1c_progress",
        "sensor.x1c_nozzle_temperature",
        "sensor.x1c_ams_b_humidity",
        "binary_sensor.x1c_printing",
        "binary_sensor.x1c_door_open",
        "switch.x1c_chamber_light",
        "image.x1c_cover_image",
    ):
        assert hass.states.get(entity_id).state == "unavailable", entity_id

    # Reconnect brings the values back.
    mock_api(status_payload=STATUS_PAYLOAD)
    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert hass.states.get("sensor.x1c_state").state == "running"
    assert hass.states.get("binary_sensor.x1c_printing").state == "on"
    assert hass.states.get("binary_sensor.x1c_online").state == "on"


async def test_v1_unique_ids_migrated(hass: HomeAssistant, mock_api) -> None:
    """Version 1 entries keep their entity ids; unique ids get the entry prefix."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.printops.const import CONF_API_KEY, CONF_URL

    mock_config_entry = MockConfigEntry(
        domain=DOMAIN,
        title="PrintOps (printops.local)",
        data={CONF_URL: BASE_URL, CONF_API_KEY: "bb_test"},
        unique_id="printops.local:8080",
        version=1,
    )
    entity_reg = er.async_get(hass)
    device_reg = dr.async_get(hass)
    mock_config_entry.add_to_hass(hass)

    old_state = entity_reg.async_get_or_create(
        "sensor", DOMAIN, "1_state", config_entry=mock_config_entry
    )
    old_humidity = entity_reg.async_get_or_create(
        "sensor", DOMAIN, "1_ams_1_humidity", config_entry=mock_config_entry
    )
    old_plug = entity_reg.async_get_or_create(
        "binary_sensor", DOMAIN, "plug_5_state", config_entry=mock_config_entry
    )
    old_plug_device = device_reg.async_get_or_create(
        config_entry_id=mock_config_entry.entry_id,
        identifiers={(DOMAIN, "plug_5")},
        name="Printer plug",
    )

    mock_api()
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    entry_id = mock_config_entry.entry_id
    migrated_state = entity_reg.async_get(old_state.entity_id)
    assert migrated_state.unique_id == f"{entry_id}_1_state"
    migrated_humidity = entity_reg.async_get(old_humidity.entity_id)
    assert migrated_humidity.unique_id == f"{entry_id}_1_ams_1_humidity"
    migrated_plug = entity_reg.async_get(old_plug.entity_id)
    assert migrated_plug.unique_id == f"{entry_id}_plug_5_state"

    # The entities still have the same entity ids (history is kept) and are alive.
    assert hass.states.get(old_state.entity_id).state == "running"
    assert hass.states.get(old_humidity.entity_id).state == "12"
    assert hass.states.get(old_plug.entity_id).state == "on"

    # The plug device keeps its registry id but gets entry-scoped identifiers.
    migrated_device = device_reg.async_get(old_plug_device.id)
    assert migrated_device.identifiers == {(DOMAIN, f"{entry_id}_plug_5")}

    assert mock_config_entry.version == 2


async def test_second_instance_gets_entities(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_config_entry_second: MockConfigEntry,
    mock_api,
) -> None:
    """Two PrintOps instances with the same printer database id coexist."""
    mock_api()
    mock_api(
        base_url=BASE_URL_2,
        printers_payload=PRINTERS_SECOND_PAYLOAD,
        status_payload=STATUS_SECOND_PAYLOAD,
    )
    mock_config_entry.add_to_hass(hass)
    mock_config_entry_second.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    # Setting up the component loads both config entries.
    assert mock_config_entry.state is ConfigEntryState.LOADED
    assert mock_config_entry_second.state is ConfigEntryState.LOADED

    # Both instances report printer id 1; both entity sets must exist.
    assert hass.states.get("sensor.x1c_state").state == "running"
    assert hass.states.get("sensor.p1s_state").state == "running"

    entity_reg = er.async_get(hass)
    unique_ids = {
        entry.unique_id
        for entry in entity_reg.entities.get_entries_for_config_entry_id(mock_config_entry_second.entry_id)
    }
    assert f"{mock_config_entry_second.entry_id}_1_state" in unique_ids


async def test_queue_service_selects_instance(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_config_entry_second: MockConfigEntry,
    mock_api,
) -> None:
    """Queue item services can target a specific PrintOps instance."""
    mock_api()
    mock_api(
        base_url=BASE_URL_2,
        printers_payload=PRINTERS_SECOND_PAYLOAD,
        status_payload=STATUS_SECOND_PAYLOAD,
    )
    mock_config_entry.add_to_hass(hass)
    mock_config_entry_second.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    device_reg = dr.async_get(hass)
    printer_device = device_reg.async_get_device(identifiers={(DOMAIN, "00M09A3B2C0999")})

    calls: list[object] = []
    second = hass.data[DOMAIN][mock_config_entry_second.entry_id]
    original = second.client.async_start_queue_item

    async def _spy(item_id, skip_filament_check=False):
        calls.append((item_id, skip_filament_check))
        return await original(item_id, skip_filament_check)

    second.client.async_start_queue_item = _spy

    await hass.services.async_call(
        DOMAIN,
        "start_queue_item",
        {"item_id": 11, "device_id": printer_device.id},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert calls == [(11, False)]


async def test_queue_service_rejects_foreign_target(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """A target that resolves to no configured instance is rejected."""
    mock_api()
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    with pytest.raises(HomeAssistantError, match="Target does not belong"):
        await hass.services.async_call(
            DOMAIN,
            "cancel_queue_item",
            {"item_id": 11, "device_id": "does-not-exist"},
            blocking=True,
        )


async def test_ams_units_get_separate_devices(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """Each AMS unit is its own device, named after the PrintOps convention."""
    two_units = [
        {**STATUS_PAYLOAD["ams"][0], "id": 0},
        {**STATUS_PAYLOAD["ams"][0], "id": 1, "humidity": 9},
    ]
    mock_api(status_payload={**STATUS_PAYLOAD, "ams": two_units})
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    device_reg = dr.async_get(hass)
    unit_a = device_reg.async_get_device(identifiers={(DOMAIN, "00M09A3B2C00123_ams_0")})
    unit_b = device_reg.async_get_device(identifiers={(DOMAIN, "00M09A3B2C00123_ams_1")})
    assert unit_a is not None and unit_a.name == "X1C AMS-A"
    assert unit_b is not None and unit_b.name == "X1C AMS-B"

    # Unit id 128 is an AMS HT module: label HT-A.
    ht_units = [{"id": 128, "humidity": 8, "temp": 30, "dry_time": None, "tray": []}]
    mock_api(status_payload={**STATUS_PAYLOAD, "ams": ht_units})
    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    ht = device_reg.async_get_device(identifiers={(DOMAIN, "00M09A3B2C00123_ams_128")})
    assert ht is not None and ht.name == "X1C HT-A"
    assert ht.model == "AMS HT"

    # The entities live on their unit's device and are distinguishable.
    entity_reg = er.async_get(hass)
    entry = entity_reg.async_get("sensor.x1c_ams_b_humidity")
    assert entry.device_id == unit_b.id


def test_with_via_device_helper(monkeypatch) -> None:
    """via_device_id is used when HA supports it, via_device otherwise."""
    from homeassistant.helpers.device_registry import DeviceInfo

    from custom_components.printops.entity import SUPPORTS_VIA_DEVICE_ID, with_via_device

    hub_id = "abc123"

    if SUPPORTS_VIA_DEVICE_ID:
        info = with_via_device({"identifiers": {(DOMAIN, "plug_1")}}, hub_id, (DOMAIN, "entry"))
        assert info["via_device_id"] == hub_id
    else:
        info = with_via_device({"identifiers": {(DOMAIN, "plug_1")}}, hub_id, (DOMAIN, "entry"))
        assert info["via_device"] == (DOMAIN, "entry")
        monkeypatch.setitem(DeviceInfo.__annotations__, "via_device_id", "str")
        import custom_components.printops.entity as entity_mod

        monkeypatch.setattr(entity_mod, "SUPPORTS_VIA_DEVICE_ID", True)
        info = with_via_device({"identifiers": {(DOMAIN, "plug_1")}}, hub_id, (DOMAIN, "entry"))
        assert info["via_device_id"] == hub_id and "via_device" not in info
