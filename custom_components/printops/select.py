"""Selects for PrintOps printers."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import PrintOpsConfigEntry
from .api import PrintOpsAuthError, PrintOpsError
from .coordinator import PrintOpsDataUpdateCoordinator
from .entity import PrintOpsPrinterEntity

SPEED_LEVELS: dict[str, int] = {"silent": 1, "standard": 2, "sport": 3, "ludicrous": 4}


class PrintOpsPrintSpeedSelect(PrintOpsPrinterEntity, SelectEntity):
    """Print speed mode of the printer (silent/standard/sport/ludicrous)."""

    _attr_translation_key = "print_speed"
    _attr_options = list(SPEED_LEVELS)
    _attr_icon = "mdi:speedometer"

    def __init__(self, coordinator: PrintOpsDataUpdateCoordinator, printer_id: int) -> None:
        super().__init__(coordinator, printer_id)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{printer_id}_print_speed"

    @property
    def current_option(self) -> str | None:
        status = self.status
        if status is None or status.speed_level is None:
            return None
        for name, level in SPEED_LEVELS.items():
            if level == status.speed_level:
                return name
        return None

    async def async_select_option(self, option: str) -> None:
        if option not in SPEED_LEVELS:
            raise ServiceValidationError(f"Unknown print speed: {option}")
        try:
            await self.coordinator.client.async_set_print_speed(self._printer_id, SPEED_LEVELS[option])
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
    """Set up one print speed select per printer."""
    coordinator = entry.runtime_data
    known: set[int] = set()

    @callback
    def _async_add() -> None:
        new = [
            PrintOpsPrintSpeedSelect(coordinator, printer_id)
            for printer_id in coordinator.data.printers
            if printer_id not in known
        ]
        known.update(coordinator.data.printers)
        if new:
            async_add_entities(new)

    _async_add()
    entry.async_on_unload(coordinator.async_add_listener(_async_add))
