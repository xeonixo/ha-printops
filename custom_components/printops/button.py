"""Buttons for PrintOps printers."""

from __future__ import annotations

from collections.abc import Awaitable

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import PrintOpsConfigEntry
from .coordinator import PrintOpsDataUpdateCoordinator
from .entity import PrintOpsPrinterEntity, call_printops, setup_coordinator_entities


class PrintOpsActionButton(PrintOpsPrinterEntity, ButtonEntity):
    """A button that triggers a printer action via the PrintOps API."""

    def __init__(
        self,
        coordinator: PrintOpsDataUpdateCoordinator,
        printer_id: int,
        translation_key: str,
        action: Awaitable,
    ) -> None:
        super().__init__(coordinator, printer_id)
        self._attr_translation_key = translation_key
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{printer_id}_{translation_key}"
        self._action = action

    async def async_press(self) -> None:
        await call_printops(self.coordinator, self._action(self._printer_id))


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PrintOpsConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up action buttons per printer."""
    coordinator = entry.runtime_data
    client = coordinator.client

    BUTTONS = (
        ("pause_print_button", lambda pid: client.async_pause_print(pid)),
        ("resume_print_button", lambda pid: client.async_resume_print(pid)),
        ("stop_print_button", lambda pid: client.async_stop_print(pid)),
        ("clear_plate", lambda pid: client.async_clear_plate(pid)),
        ("clear_hms_errors", lambda pid: client.async_clear_hms_errors(pid)),
        ("refresh_status", lambda pid: client.async_refresh_status(pid)),
        ("connect_printer", lambda pid: client.async_connect_printer(pid)),
        ("disconnect_printer", lambda pid: client.async_disconnect_printer(pid)),
    )

    def build(known: set) -> list[ButtonEntity]:
        new = [
            PrintOpsActionButton(coordinator, printer_id, translation_key, action)
            for printer_id in coordinator.data.printers
            if printer_id not in known
            for translation_key, action in BUTTONS
        ]
        known.update(coordinator.data.printers)
        return new

    setup_coordinator_entities(entry, async_add_entities, build)
