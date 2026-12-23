"""Base entity for PrintOps."""

from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import PrintOpsDataUpdateCoordinator
from .models import Printer, PrinterStatus, SmartPlug

# via_device_id replaced via_device in newer Home Assistant; keep supporting
# the minimum HA version (2025.1) via the legacy key (removed in HA 2027.12).
SUPPORTS_VIA_DEVICE_ID = "via_device_id" in DeviceInfo.__annotations__


def via_device_kwargs(
    via_device_id: str | None, legacy_identifiers: tuple[str, str]
) -> dict[str, Any]:
    """Keyword arguments that attach a parent device to a DeviceInfo.

    Newer Home Assistant versions read ``via_device_id`` (DeviceInfo is a
    dataclass there — setting it through mapping access is deprecated and
    stops working in HA 2027.12, so always pass it as a keyword); older
    versions use ``via_device``. Both keywords are accepted by the
    DeviceInfo constructor on their respective version.
    """
    if SUPPORTS_VIA_DEVICE_ID:
        if via_device_id:
            return {"via_device_id": via_device_id}
    elif legacy_identifiers:
        return {"via_device": legacy_identifiers}
    return {}


def ams_unit_label(unit_id: int) -> str:
    """AMS unit label matching the PrintOps convention (AMS-A, HT-B, ...)."""
    if unit_id >= 128:
        return f"HT-{chr(65 + unit_id - 128)}"
    return f"AMS-{chr(65 + unit_id)}"


class PrintOpsPrinterEntity(CoordinatorEntity[PrintOpsDataUpdateCoordinator]):
    """Entity attached to one printer device."""

    _attr_has_entity_name = True
    # Set on entities that stay available while the printer is disconnected
    # (e.g. the online binary sensor); everything else goes unavailable so
    # stale PrintOps status is not mistaken for live data.
    _attr_available_when_disconnected: bool = False

    def __init__(self, coordinator: PrintOpsDataUpdateCoordinator, printer_id: int) -> None:
        super().__init__(coordinator)
        self._printer_id = printer_id
        printer = coordinator.data.printers[printer_id]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, printer.serial_number)},
            name=printer.name,
            manufacturer="PrintOps",
            model=printer.model,
            sw_version=printer.firmware_version,
            serial_number=printer.serial_number,
        )

    @property
    def printer(self) -> Printer:
        return self.coordinator.data.printers[self._printer_id]

    @property
    def status(self) -> PrinterStatus | None:
        return self.coordinator.data.statuses.get(self._printer_id)

    @property
    def available(self) -> bool:
        status = self.status
        return (
            super().available
            and status is not None
            and (self._attr_available_when_disconnected or status.connected)
        )


class PrintOpsHubEntity(CoordinatorEntity[PrintOpsDataUpdateCoordinator]):
    """Entity attached to the PrintOps hub device (queue, plugs)."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: PrintOpsDataUpdateCoordinator) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="PrintOps",
            manufacturer="PrintOps",
        )


class PrintOpsAmsDeviceEntity(PrintOpsPrinterEntity):
    """Entity attached to a separate device for one AMS unit of a printer."""

    def __init__(
        self,
        coordinator: PrintOpsDataUpdateCoordinator,
        printer_id: int,
        unit_id: int,
    ) -> None:
        super().__init__(coordinator, printer_id)
        self._unit_id = unit_id
        printer = coordinator.data.printers[printer_id]
        label = ams_unit_label(unit_id)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{printer.serial_number}_ams_{unit_id}")},
            name=f"{printer.name} {label}",
            manufacturer="PrintOps",
            model="AMS" if unit_id < 128 else "AMS HT",
        )


class PrintOpsPlugEntity(CoordinatorEntity[PrintOpsDataUpdateCoordinator]):
    """Entity attached to one smart plug device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: PrintOpsDataUpdateCoordinator, plug_id: int) -> None:
        super().__init__(coordinator)
        self._plug_id = plug_id
        plug = self._find_plug(plug_id)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{coordinator.config_entry.entry_id}_plug_{plug_id}")},
            name=plug.name if plug else f"Plug {plug_id}",
            manufacturer="PrintOps",
            **via_device_kwargs(
                coordinator.hub_device_id, (DOMAIN, coordinator.config_entry.entry_id)
            ),
        )

    def _find_plug(self, plug_id: int) -> SmartPlug | None:
        for plug in self.coordinator.data.plugs:
            if plug.id == plug_id:
                return plug
        return None

    @property
    def plug(self) -> SmartPlug | None:
        return self._find_plug(self._plug_id)

    @property
    def available(self) -> bool:
        return super().available and self.plug is not None
