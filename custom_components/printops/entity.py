"""Base entity for PrintOps."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import PrintOpsDataUpdateCoordinator
from .models import Printer, PrinterStatus, SmartPlug


class PrintOpsPrinterEntity(CoordinatorEntity[PrintOpsDataUpdateCoordinator]):
    """Entity attached to one printer device."""

    _attr_has_entity_name = True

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
        return super().available and self.status is not None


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


class PrintOpsPlugEntity(CoordinatorEntity[PrintOpsDataUpdateCoordinator]):
    """Entity attached to one smart plug device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: PrintOpsDataUpdateCoordinator, plug_id: int) -> None:
        super().__init__(coordinator)
        self._plug_id = plug_id
        plug = self._find_plug(plug_id)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"plug_{plug_id}")},
            name=plug.name if plug else f"Plug {plug_id}",
            manufacturer="PrintOps",
            via_device=(DOMAIN, coordinator.config_entry.entry_id),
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
