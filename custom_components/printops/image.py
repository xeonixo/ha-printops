"""Cover image of the current print."""

from __future__ import annotations

import logging

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import PrintOpsConfigEntry
from .api import PrintOpsError
from .coordinator import PrintOpsDataUpdateCoordinator
from .entity import PrintOpsPrinterEntity

_LOGGER = logging.getLogger(__name__)


class PrintOpsCoverImage(PrintOpsPrinterEntity, ImageEntity):
    """Cover image of the current print; timestamp bumps when a new print starts."""

    # PrintOps serves the cover as PNG (verified against the source);
    # clients that pick a decoder from the Content-Type header rely on this.
    _attr_content_type = "image/png"

    def __init__(self, coordinator: PrintOpsDataUpdateCoordinator, printer_id: int) -> None:
        PrintOpsPrinterEntity.__init__(self, coordinator, printer_id)
        ImageEntity.__init__(self, coordinator.hass)
        self._printer_id = printer_id
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{printer_id}_cover"
        self._attr_translation_key = "cover"
        self._attr_image_last_updated = dt_util.utcnow()
        self._print_key: tuple[str | None, str | None] | None = None

    async def async_added_to_hass(self) -> None:
        """Remember the running print so the timestamp only bumps on new prints."""
        await super().async_added_to_hass()
        status = self.status
        self._print_key = (status.gcode_file, status.subtask_name) if status is not None else None

    @callback
    def _handle_coordinator_update(self) -> None:
        status = self.status
        print_key = (status.gcode_file, status.subtask_name) if status is not None else None
        if print_key != self._print_key:
            self._print_key = print_key
            self._attr_image_last_updated = dt_util.utcnow()
        super()._handle_coordinator_update()

    async def async_image(self) -> bytes | None:
        status = self.status
        if status is None:
            return None
        try:
            return await self.coordinator.client.async_get_printer_cover(self._printer_id)
        except PrintOpsError as err:
            _LOGGER.debug("Cover image unavailable for printer %s: %s", self._printer_id, err)
            return None


class PrintOpsCameraImage(PrintOpsPrinterEntity, ImageEntity):
    """Live snapshot of the printer camera, refreshed with every poll."""

    _attr_content_type = "image/jpeg"

    def __init__(self, coordinator: PrintOpsDataUpdateCoordinator, printer_id: int) -> None:
        PrintOpsPrinterEntity.__init__(self, coordinator, printer_id)
        ImageEntity.__init__(self, coordinator.hass)
        self._printer_id = printer_id
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{printer_id}_camera_snapshot"
        self._attr_translation_key = "camera_snapshot"

    @callback
    def _handle_coordinator_update(self) -> None:
        # Each refresh may carry a new frame; bump the timestamp so clients reload.
        self._attr_image_last_updated = dt_util.utcnow()
        super()._handle_coordinator_update()

    async def async_image(self) -> bytes | None:
        if self.status is None or not self.status.ipcam:
            return None
        try:
            return await self.coordinator.client.async_get_camera_snapshot(self._printer_id)
        except PrintOpsError as err:
            _LOGGER.debug("Camera snapshot unavailable for printer %s: %s", self._printer_id, err)
            return None


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PrintOpsConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up one cover image per printer."""
    coordinator = entry.runtime_data
    known_printers: set[int] = set()

    @callback
    def _async_add_printer_entities() -> None:
        new = []
        for printer_id in coordinator.data.printers:
            if printer_id not in known_printers:
                known_printers.add(printer_id)
                new.append(PrintOpsCoverImage(coordinator, printer_id))
                new.append(PrintOpsCameraImage(coordinator, printer_id))
        if new:
            async_add_entities(new)

    _async_add_printer_entities()
    entry.async_on_unload(coordinator.async_add_listener(_async_add_printer_entities))
