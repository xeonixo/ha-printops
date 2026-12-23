"""Switches for PrintOps printers and smart plugs."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import PrintOpsConfigEntry
from .api import PrintOpsAuthError, PrintOpsError
from .const import PrinterState
from .coordinator import PrintOpsDataUpdateCoordinator
from .entity import PrintOpsPlugEntity, PrintOpsPrinterEntity


class PrintOpsAmsBackupSwitch(PrintOpsPrinterEntity, SwitchEntity):
    """AMS Filament Backup: auto-switch to a backup spool on runout."""

    _attr_translation_key = "ams_filament_backup"
    _attr_icon = "mdi:swap-vertical"

    def __init__(self, coordinator: PrintOpsDataUpdateCoordinator, printer_id: int) -> None:
        super().__init__(coordinator, printer_id)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{printer_id}_ams_filament_backup"

    @property
    def is_on(self) -> bool | None:
        status = self.status
        if status is None:
            return None
        return status.ams_filament_backup

    async def _async_set(self, on: bool) -> None:
        try:
            await self.coordinator.client.async_set_ams_backup(self._printer_id, on)
        except PrintOpsAuthError as err:
            raise HomeAssistantError(f"PrintOps rejected the API key: {err}") from err
        except PrintOpsError as err:
            raise HomeAssistantError(str(err)) from err
        await self.coordinator.async_request_refresh()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_set(False)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PrintOpsConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up PrintOps switches."""
    coordinator = entry.runtime_data
    known: set[int] = set()
    known_plugs: set[int] = set()
    known_backup: set[int] = set()

    @callback
    def _async_add() -> None:
        new: list[SwitchEntity] = [
            PrintOpsChamberLightSwitch(coordinator, printer_id)
            for printer_id in coordinator.data.printers
            if printer_id not in known
        ]
        known.update(coordinator.data.printers)
        for printer_id in coordinator.data.printers:
            status = coordinator.data.statuses.get(printer_id)
            if (
                printer_id not in known_backup
                and status is not None
                and status.ams_filament_backup is not None
            ):
                known_backup.add(printer_id)
                new.append(PrintOpsAmsBackupSwitch(coordinator, printer_id))
        # MQTT plugs are monitor-only; PrintOps rejects control calls for them.
        for plug in coordinator.data.plugs:
            if plug.id not in known_plugs:
                known_plugs.add(plug.id)
                if plug.plug_type != "mqtt":
                    new.append(PrintOpsPlugSwitch(coordinator, plug.id))
        if new:
            async_add_entities(new)

    _async_add()
    entry.async_on_unload(coordinator.async_add_listener(_async_add))


class PrintOpsPlugSwitch(PrintOpsPlugEntity, SwitchEntity):
    """On/off switch for a smart plug (not created for monitor-only MQTT plugs)."""

    _attr_translation_key = "plug_switch"

    def __init__(self, coordinator: PrintOpsDataUpdateCoordinator, plug_id: int) -> None:
        super().__init__(coordinator, plug_id)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_plug_{plug_id}_switch"

    @property
    def is_on(self) -> bool | None:
        plug = self.plug
        if plug is None or plug.last_state is None:
            return None
        return plug.last_state.lower() == "on"

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_control("on")

    async def async_turn_off(self, **kwargs: Any) -> None:
        plug = self.plug
        if plug is not None and plug.printer_id is not None:
            status = self.coordinator.data.statuses.get(plug.printer_id)
            if status is not None and status.state in (PrinterState.RUNNING, PrinterState.PAUSE):
                raise HomeAssistantError(
                    f"Printer {self.coordinator.data.printers[plug.printer_id].name} is printing — "
                    "switching off its power plug was blocked"
                )
        await self._async_control("off")

    async def _async_control(self, action: str) -> None:
        try:
            await self.coordinator.client.async_control_plug(self._plug_id, action)
        except PrintOpsAuthError as err:
            raise HomeAssistantError(f"PrintOps rejected the API key: {err}") from err
        except PrintOpsError as err:
            raise HomeAssistantError(str(err)) from err
        await self.coordinator.async_request_refresh()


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
