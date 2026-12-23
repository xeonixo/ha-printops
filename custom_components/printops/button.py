"""Buttons for PrintOps printers."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import PrintOpsConfigEntry
from .api import PrintOpsAuthError, PrintOpsError
from .coordinator import PrintOpsDataUpdateCoordinator
from .entity import PrintOpsPrinterEntity


class PrintOpsClearPlateButton(PrintOpsPrinterEntity, ButtonEntity):
    """Acknowledge that the build plate was cleared for the next queued print."""

    _attr_translation_key = "clear_plate"
    _attr_icon = "mdi:check-underline-circle-outline"

    def __init__(self, coordinator: PrintOpsDataUpdateCoordinator, printer_id: int) -> None:
        super().__init__(coordinator, printer_id)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{printer_id}_clear_plate"

    async def async_press(self) -> None:
        try:
            await self.coordinator.client.async_clear_plate(self._printer_id)
        except PrintOpsAuthError as err:
            raise HomeAssistantError(f"PrintOps rejected the API key: {err}") from err
        except PrintOpsError as err:
            raise HomeAssistantError(str(err)) from err
        await self.coordinator.async_request_refresh()


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PrintOpsConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up one clear-plate button per printer."""
    coordinator = entry.runtime_data
    known: set[int] = set()

    @callback
    def _async_add() -> None:
        new = [
            PrintOpsClearPlateButton(coordinator, printer_id)
            for printer_id in coordinator.data.printers
            if printer_id not in known
        ]
        known.update(coordinator.data.printers)
        if new:
            async_add_entities(new)

    _async_add()
    entry.async_on_unload(coordinator.async_add_listener(_async_add))
