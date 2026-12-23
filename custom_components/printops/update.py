"""Firmware update entities (info-only: PrintOps can upload, not install)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.update import UpdateEntity, UpdateEntityFeature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import PrintOpsConfigEntry
from .coordinator import PrintOpsDataUpdateCoordinator
from .entity import PrintOpsPrinterEntity


class PrintOpsFirmwareUpdateEntity(PrintOpsPrinterEntity, UpdateEntity):
    """Latest printer firmware as an update entity.

    PrintOps downloads firmware and uploads it to the printer's SD card
    (admin-only, not available to API keys), and the actual install must be
    confirmed on the printer's screen — so this entity is info-only and
    offers no install action.
    """

    _attr_translation_key = "firmware"
    _attr_title = "Printer firmware"
    _attr_supported_features = UpdateEntityFeature(0)

    def __init__(self, coordinator: PrintOpsDataUpdateCoordinator, printer_id: int) -> None:
        super().__init__(coordinator, printer_id)
        self._printer_id = printer_id
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{printer_id}_firmware"

    def _update_info(self) -> Any:
        return next(
            (f for f in self.coordinator.data.firmware if f.printer_id == self._printer_id),
            None,
        )

    @property
    def available(self) -> bool:
        return super().available and self._update_info() is not None

    @property
    def installed_version(self) -> str | None:
        info = self._update_info()
        return info.current_version if info else None

    @property
    def latest_version(self) -> str | None:
        info = self._update_info()
        if info is None:
            return None
        return info.latest_version if info.update_available else info.current_version


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PrintOpsConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up one firmware update entity per printer."""
    coordinator = entry.runtime_data
    known_printers: set[int] = set()

    @callback
    def _async_add_printer_entities() -> None:
        new: list[UpdateEntity] = []
        for printer_id in coordinator.data.printers:
            if printer_id not in known_printers:
                known_printers.add(printer_id)
                new.append(PrintOpsFirmwareUpdateEntity(coordinator, printer_id))
        if new:
            async_add_entities(new)

    _async_add_printer_entities()
    entry.async_on_unload(coordinator.async_add_listener(_async_add_printer_entities))
