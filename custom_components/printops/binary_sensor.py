"""Binary sensors for PrintOps printers and smart plugs."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import PrintOpsConfigEntry
from .const import PrinterState
from .coordinator import PrintOpsDataUpdateCoordinator
from .entity import PrintOpsPlugEntity, PrintOpsPrinterEntity
from .models import PrinterStatus


@dataclass(frozen=True, kw_only=True)
class PrintOpsBinarySensorDescription(BinarySensorEntityDescription):
    """Describes a printer binary sensor."""

    is_on_fn: Callable[[PrinterStatus], bool | None]
    available_fn: Callable[[PrinterStatus], bool] = lambda status: True
    available_when_disconnected: bool = False


PRINTER_BINARY_SENSORS: tuple[PrintOpsBinarySensorDescription, ...] = (
    PrintOpsBinarySensorDescription(
        key="online",
        translation_key="online",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        is_on_fn=lambda s: s.connected,
        # Always available so a disconnected printer still reports "off".
        available_fn=lambda s: True,
        available_when_disconnected=True,
    ),
    PrintOpsBinarySensorDescription(
        key="printing",
        translation_key="printing",
        device_class=BinarySensorDeviceClass.RUNNING,
        is_on_fn=lambda s: s.state == PrinterState.RUNNING,
    ),
    PrintOpsBinarySensorDescription(
        key="door_open",
        translation_key="door_open",
        device_class=BinarySensorDeviceClass.DOOR,
        is_on_fn=lambda s: s.door_open,
    ),
    PrintOpsBinarySensorDescription(
        key="chamber_light",
        translation_key="chamber_light",
        device_class=BinarySensorDeviceClass.LIGHT,
        is_on_fn=lambda s: s.chamber_light,
    ),
    PrintOpsBinarySensorDescription(
        key="sdcard",
        translation_key="sdcard",
        icon="mdi:sd",
        is_on_fn=lambda s: s.sdcard,
    ),
    PrintOpsBinarySensorDescription(
        key="timelapse",
        translation_key="timelapse",
        icon="mdi:video",
        is_on_fn=lambda s: s.timelapse,
    ),
    PrintOpsBinarySensorDescription(
        key="awaiting_plate_clear",
        translation_key="awaiting_plate_clear",
        icon="mdi:tray-alert",
        is_on_fn=lambda s: s.awaiting_plate_clear,
    ),
    PrintOpsBinarySensorDescription(
        key="camera_enabled",
        translation_key="camera_enabled",
        icon="mdi:cctv",
        is_on_fn=lambda s: s.ipcam,
    ),
    PrintOpsBinarySensorDescription(
        key="wired_network",
        translation_key="wired_network",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        is_on_fn=lambda s: s.wired_network,
        available_fn=lambda s: s.wired_network is not None,
    ),
    PrintOpsBinarySensorDescription(
        key="queue_preheat",
        translation_key="queue_preheat",
        icon="mdi:radiator",
        is_on_fn=lambda s: s.queue_preheat is not None,
        available_fn=lambda s: s.queue_preheat is not None,
    ),
    PrintOpsBinarySensorDescription(
        key="local_control",
        translation_key="local_control",
        icon="mdi:lan-connect",
        is_on_fn=lambda s: bool((s.control_connection or {}).get("local_control_available")),
        available_fn=lambda s: s.control_connection is not None,
    ),
)


class PrintOpsPrinterBinarySensor(PrintOpsPrinterEntity, BinarySensorEntity):
    """A printer binary sensor."""

    entity_description: PrintOpsBinarySensorDescription

    def __init__(
        self,
        coordinator: PrintOpsDataUpdateCoordinator,
        printer_id: int,
        description: PrintOpsBinarySensorDescription,
    ) -> None:
        super().__init__(coordinator, printer_id)
        self.entity_description = description
        self._attr_available_when_disconnected = description.available_when_disconnected
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{printer_id}_{description.key}"

    @property
    def is_on(self) -> bool | None:
        status = self.status
        if status is None:
            return None
        return self.entity_description.is_on_fn(status)

    @property
    def available(self) -> bool:
        status = self.status
        return super().available and status is not None and self.entity_description.available_fn(status)


class PrintOpsPlugBinarySensor(PrintOpsPlugEntity, BinarySensorEntity):
    """On/off state of a smart plug."""

    entity_description = BinarySensorEntityDescription(
        key="plug_state",
        translation_key="plug_state",
        device_class=BinarySensorDeviceClass.POWER,
    )

    def __init__(self, coordinator: PrintOpsDataUpdateCoordinator, plug_id: int) -> None:
        super().__init__(coordinator, plug_id)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_plug_{plug_id}_state"

    @property
    def is_on(self) -> bool | None:
        plug = self.plug
        if plug is None or plug.last_state is None:
            return None
        return plug.last_state.lower() == "on"


class PrintOpsFirmwareUpdateBinarySensor(PrintOpsPrinterEntity, BinarySensorEntity):
    """Whether a firmware update is available for the printer."""

    _attr_translation_key = "firmware_update"
    _attr_device_class = BinarySensorDeviceClass.UPDATE

    def __init__(self, coordinator: PrintOpsDataUpdateCoordinator, printer_id: int) -> None:
        super().__init__(coordinator, printer_id)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{printer_id}_firmware_update"

    def _update_info(self) -> Any:
        return next(
            (f for f in self.coordinator.data.firmware if f.printer_id == self._printer_id), None
        )

    @property
    def is_on(self) -> bool | None:
        info = self._update_info()
        if info is None:
            return None
        return info.update_available

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        info = self._update_info()
        if info is None:
            return {}
        return {
            "current_version": info.current_version,
            "latest_version": info.latest_version,
        }


class PrintOpsCameraStreamBinarySensor(PrintOpsPrinterEntity, BinarySensorEntity):
    """Whether the printer's camera stream is active (slow-refresh endpoint)."""

    _attr_translation_key = "camera_stream_active"
    _attr_device_class = BinarySensorDeviceClass.RUNNING

    def __init__(self, coordinator: PrintOpsDataUpdateCoordinator, printer_id: int) -> None:
        super().__init__(coordinator, printer_id)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{printer_id}_camera_stream_active"

    def _camera_status(self) -> Any:
        return self.coordinator.data.camera_statuses.get(self._printer_id)

    @property
    def is_on(self) -> bool | None:
        status = self._camera_status()
        if status is None:
            return None
        return bool(status.get("active"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        status = self._camera_status()
        if status is None:
            return {}
        return {
            "has_frames": status.get("has_frames"),
            "seconds_since_frame": status.get("seconds_since_frame"),
        }

    @property
    def available(self) -> bool:
        return super().available and self._camera_status() is not None


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PrintOpsConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up PrintOps binary sensors."""
    coordinator = entry.runtime_data

    known_printers: set[int] = set()
    known_plugs: set[int] = set()

    @callback
    def _async_add_entities() -> None:
        new: list[BinarySensorEntity] = []
        for printer_id in coordinator.data.printers:
            if printer_id not in known_printers:
                known_printers.add(printer_id)
                new.extend(
                    PrintOpsPrinterBinarySensor(coordinator, printer_id, description)
                    for description in PRINTER_BINARY_SENSORS
                )
                new.append(PrintOpsFirmwareUpdateBinarySensor(coordinator, printer_id))
                new.append(PrintOpsCameraStreamBinarySensor(coordinator, printer_id))
        for plug in coordinator.data.plugs:
            if plug.id not in known_plugs:
                known_plugs.add(plug.id)
                new.append(PrintOpsPlugBinarySensor(coordinator, plug.id))
        if new:
            async_add_entities(new)

    _async_add_entities()
    entry.async_on_unload(coordinator.async_add_listener(_async_add_entities))
