"""Event entities for print lifecycle, errors and filament runout."""

from __future__ import annotations

from typing import Any

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import PrintOpsConfigEntry
from .coordinator import EVENT_SIGNAL, PrintOpsDataUpdateCoordinator
from .entity import PrintOpsPrinterEntity

EVENT_KEYS: tuple[str, ...] = (
    "print_started",
    "print_completed",
    "print_failed",
    "printer_error",
    "filament_low",
)


class PrintOpsPrinterEvent(PrintOpsPrinterEntity, EventEntity):
    """One event entity per event type on the printer device."""

    def __init__(
        self,
        coordinator: PrintOpsDataUpdateCoordinator,
        printer_id: int,
        event_key: str,
    ) -> None:
        super().__init__(coordinator, printer_id)
        self._event_key = event_key
        self._attr_translation_key = event_key
        self._attr_event_types = [event_key]
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{printer_id}_{event_key}"

    @callback
    def _async_handle_dispatcher(self, payload: dict[str, Any]) -> None:
        if payload.get("printer_id") != self._printer_id or payload.get("event_type") != self._event_key:
            return
        self._trigger_event(self._event_key, payload.get("data") or {})
        self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        """Subscribe to events from the WebSocket/poll event detection."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(self.hass, EVENT_SIGNAL, self._async_handle_dispatcher)
        )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PrintOpsConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the PrintOps event entities."""
    coordinator = entry.runtime_data
    known: set[int] = set()

    @callback
    def _async_add() -> None:
        new = [
            PrintOpsPrinterEvent(coordinator, printer_id, event_key)
            for printer_id in coordinator.data.printers
            if printer_id not in known
            for event_key in EVENT_KEYS
        ]
        known.update(coordinator.data.printers)
        if new:
            async_add_entities(new)

    _async_add()
    entry.async_on_unload(coordinator.async_add_listener(_async_add))
