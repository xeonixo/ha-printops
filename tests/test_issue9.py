"""Tests for issue #9: cover content type and via_device_id kwargs."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.printops.const import DOMAIN


async def _setup(hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api) -> None:
    mock_api()
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()


def _get_entity(hass: HomeAssistant, platform: str, entity_id: str):
    return hass.data[platform].get_entity(entity_id)


async def test_image_content_types(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """The cover is served as PNG, the camera snapshot as JPEG."""
    await _setup(hass, mock_config_entry, mock_api)

    cover = _get_entity(hass, "image", "image.x1c_cover_image")
    assert cover is not None
    assert cover.content_type == "image/png"

    snapshot = _get_entity(hass, "image", "image.x1c_camera_snapshot")
    assert snapshot is not None
    assert snapshot.content_type == "image/jpeg"


async def test_plug_device_via_device_id(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """The plug device is linked to the hub via via_device_id (keyword, no mapping access)."""


    await _setup(hass, mock_config_entry, mock_api)

    device_reg = dr.async_get(hass)
    plug_device = device_reg.async_get_device(
        identifiers={(DOMAIN, f"{mock_config_entry.entry_id}_plug_5")}
    )
    assert plug_device is not None

    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]
    # DeviceEntry.via_device_id exists on all supported HA versions
    # (2025.1 already stores it; the DeviceInfo input key differs).
    assert plug_device.via_device_id == coordinator.hub_device_id


def test_device_info_setitem_not_used_by_helper() -> None:
    """Building a DeviceInfo from our kwargs never triggers deprecated mapping access."""
    from homeassistant.helpers.device_registry import DeviceInfo

    import custom_components.printops.entity as entity_mod

    kwargs = entity_mod.via_device_kwargs("hub-id", (DOMAIN, "entry"))
    # On every HA version the returned keyword is a known DeviceInfo field,
    # so constructing with **kwargs cannot go through __setitem__.
    info = DeviceInfo(identifiers={(DOMAIN, "plug_1")}, manufacturer="PrintOps", **kwargs)
    if entity_mod.SUPPORTS_VIA_DEVICE_ID:
        assert info.via_device_id == "hub-id"  # pragma: no cover - dataclass HA
    else:
        assert info["via_device"] == (DOMAIN, "entry")  # pragma: no cover - TypedDict HA


def test_no_deprecation_warning_on_device_info(caplog) -> None:
    """Setting our keyword never logs the DeviceInfo mapping-access deprecation."""
    import logging

    from homeassistant.helpers.device_registry import DeviceInfo

    import custom_components.printops.entity as entity_mod

    kwargs = entity_mod.via_device_kwargs("hub-id", (DOMAIN, "entry"))
    with caplog.at_level(logging.WARNING, logger="homeassistant.helpers.device_registry"):
        DeviceInfo(identifiers={(DOMAIN, "plug_1")}, manufacturer="PrintOps", **kwargs)
    assert "sets `DeviceInfo['via_device_id']`" not in caplog.text
