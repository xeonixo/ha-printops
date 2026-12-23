"""Base entity for PrintOps."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import PrintOpsAuthError, PrintOpsError
from .const import DOMAIN
from .coordinator import PrintOpsDataUpdateCoordinator
from .models import FirmwareUpdate, Printer, PrinterStatus, SmartPlug

if TYPE_CHECKING:
    from . import PrintOpsConfigEntry

# via_device_id replaced via_device in newer Home Assistant; keep supporting
# the minimum HA version (2025.1) via the legacy key (removed in HA 2027.12).
SUPPORTS_VIA_DEVICE_ID = "via_device_id" in DeviceInfo.__annotations__


def setup_coordinator_entities(
    entry: PrintOpsConfigEntry,
    async_add_entities: AddEntitiesCallback,
    build: Callable[[set], list],
) -> None:
    """Add entities now and on every coordinator refresh.

    ``build`` receives the platform's persistent ``known`` set, adds the
    keys of the entities it creates and returns them. Platforms provide
    only their creation logic; the known-set/listener boilerplate lives
    here once.
    """
    coordinator = entry.runtime_data
    known: set = set()

    @callback
    def _async_add() -> None:
        if new := build(known):
            async_add_entities(new)

    _async_add()
    entry.async_on_unload(coordinator.async_add_listener(_async_add))


async def call_printops(coordinator: PrintOpsDataUpdateCoordinator, action: Awaitable) -> None:
    """Await a control API call, translate its errors, then refresh.

    Raises HomeAssistantError for both auth and API failures so users get
    a proper message instead of an unhandled integration error.
    """
    try:
        await action
    except PrintOpsAuthError as err:
        raise HomeAssistantError(f"PrintOps rejected the API key: {err}") from err
    except PrintOpsError as err:
        raise HomeAssistantError(str(err)) from err
    await coordinator.async_request_refresh()


def firmware_info(coordinator: PrintOpsDataUpdateCoordinator, printer_id: int) -> FirmwareUpdate | None:
    """The firmware update info of one printer, if any."""
    return next((f for f in coordinator.data.firmware if f.printer_id == printer_id), None)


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
