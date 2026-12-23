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


class PrintOpsExtruderSelect(PrintOpsPrinterEntity, SelectEntity):
    """Active nozzle selection on dual-nozzle printers (right/left)."""

    _attr_translation_key = "active_nozzle_select"
    _attr_options = ["right", "left"]
    _attr_icon = "mdi:printer-3d-nozzle"

    def __init__(self, coordinator: PrintOpsDataUpdateCoordinator, printer_id: int) -> None:
        super().__init__(coordinator, printer_id)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{printer_id}_active_nozzle_select"

    @property
    def current_option(self) -> str | None:
        status = self.status
        if status is None or status.active_extruder is None:
            return None
        return "left" if status.active_extruder == 1 else "right"

    async def async_select_option(self, option: str) -> None:
        if option not in self._attr_options:
            raise ServiceValidationError(f"Unknown nozzle: {option}")
        try:
            await self.coordinator.client.async_select_extruder(self._printer_id, 1 if option == "left" else 0)
        except PrintOpsAuthError as err:
            raise HomeAssistantError(f"PrintOps rejected the API key: {err}") from err
        except PrintOpsError as err:
            raise HomeAssistantError(str(err)) from err
        await self.coordinator.async_request_refresh()


class PrintOpsAirductSelect(PrintOpsPrinterEntity, SelectEntity):
    """Airduct mode (cooling/heating) on printers that support it."""

    _attr_translation_key = "airduct_mode"
    _attr_options = ["cooling", "heating"]
    _attr_icon = "mdi:air-filter"

    def __init__(self, coordinator: PrintOpsDataUpdateCoordinator, printer_id: int) -> None:
        super().__init__(coordinator, printer_id)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{printer_id}_airduct_mode"

    @property
    def current_option(self) -> str | None:
        status = self.status
        if status is None or status.airduct_mode is None:
            return None
        return status.airduct_mode if status.airduct_mode in self._attr_options else None

    async def async_select_option(self, option: str) -> None:
        if option not in self._attr_options:
            raise ServiceValidationError(f"Unknown airduct mode: {option}")
        try:
            await self.coordinator.client.async_set_airduct_mode(self._printer_id, option)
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
    """Set up selects per printer."""
    coordinator = entry.runtime_data
    known: set[tuple[int, str]] = set()

    @callback
    def _async_add() -> None:
        new: list[SelectEntity] = []
        for printer_id in coordinator.data.printers:
            status = coordinator.data.statuses.get(printer_id)
            if (printer_id, "print_speed") not in known:
                known.add((printer_id, "print_speed"))
                new.append(PrintOpsPrintSpeedSelect(coordinator, printer_id))
            # The nozzle selection only exists on dual-nozzle printers.
            if (
                status is not None
                and status.active_extruder is not None
                and (printer_id, "active_nozzle_select") not in known
            ):
                known.add((printer_id, "active_nozzle_select"))
                new.append(PrintOpsExtruderSelect(coordinator, printer_id))
            if status is not None and status.airduct_mode is not None and (printer_id, "airduct_mode") not in known:
                known.add((printer_id, "airduct_mode"))
                new.append(PrintOpsAirductSelect(coordinator, printer_id))
        if new:
            async_add_entities(new)

    _async_add()
    entry.async_on_unload(coordinator.async_add_listener(_async_add))
