"""Switches for PrintOps printers."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import PrintOpsConfigEntry
from .coordinator import PrintOpsDataUpdateCoordinator
from .entity import PrintOpsPrinterEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PrintOpsConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up PrintOps switches."""
    coordinator = entry.runtime_data
    known: set[int] = set()

    @callback
    def _async_add() -> None:
        new = [
            PrintOpsChamberLightSwitch(coordinator, printer_id)
            for printer_id in coordinator.data.printers
            if printer_id not in known
        ]
        known.update(coordinator.data.printers)
        if new:
            async_add_entities(new)

    _async_add()
    entry.async_on_unload(coordinator.async_add_listener(_async_add))


class PrintOpsChamberLightSwitch(PrintOpsPrinterEntity, SwitchEntity):
    """Chamber light switch for a printer."""

    _attr_translation_key = "chamber_light"
    _attr_icon = "mdi:lightbulb"

    def __init__(self, coordinator: PrintOpsDataUpdateCoordinator, printer_id: int) -> None:
        super().__init__(coordinator, printer_id)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{printer_id}_chamber_light_switch"

    @property
    def is_on(self) -> bool | None:
        status = self.status
        if status is None:
            return None
        return status.chamber_light

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.client.async_set_chamber_light(self._printer_id, True)
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.client.async_set_chamber_light(self._printer_id, False)
        await self.coordinator.async_request_refresh()
