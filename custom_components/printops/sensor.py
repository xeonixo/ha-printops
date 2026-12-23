"""Sensors for PrintOps printers and the queue."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    UnitOfEnergy,
    UnitOfMass,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import PrintOpsConfigEntry
from .coordinator import PrintOpsDataUpdateCoordinator
from .entity import (
    PrintOpsAmsDeviceEntity,
    PrintOpsHubEntity,
    PrintOpsPlugEntity,
    PrintOpsPrinterEntity,
    setup_coordinator_entities,
)
from .models import MaintenanceOverview, PrinterLastPrint, PrinterStatus


@dataclass(frozen=True, kw_only=True)
class PrintOpsSensorDescription(SensorEntityDescription):
    """Describes a printer sensor with a value extractor."""

    value_fn: Callable[[PrinterStatus], Any]
    attrs_fn: Callable[[PrinterStatus], dict[str, Any]] | None = None
    available_fn: Callable[[PrinterStatus], bool] = lambda status: True


@dataclass(frozen=True, kw_only=True)
class PrintOpsMaintenanceDescription(SensorEntityDescription):
    """Describes a per-printer maintenance sensor."""

    value_fn: Callable[[MaintenanceOverview], Any]


def _temp(key: str) -> Callable[[PrinterStatus], Any]:
    return lambda status: status.temperatures.get(key)


def _has_temp(key: str) -> Callable[[PrinterStatus], bool]:
    return lambda status: key in status.temperatures


PRINTER_SENSORS: tuple[PrintOpsSensorDescription, ...] = (
    PrintOpsSensorDescription(
        key="state",
        translation_key="printer_state",
        icon="mdi:printer-3d",
        value_fn=lambda s: (s.state or "unknown").lower(),
    ),
    PrintOpsSensorDescription(
        key="stage",
        translation_key="stage",
        icon="mdi:list-status",
        value_fn=lambda s: s.stage_name,
    ),
    PrintOpsSensorDescription(
        key="progress",
        translation_key="progress",
        native_unit_of_measurement=PERCENTAGE,
        icon="mdi:progress-clock",
        value_fn=lambda s: s.progress,
    ),
    PrintOpsSensorDescription(
        key="remaining_time",
        translation_key="remaining_time",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        icon="mdi:timer-outline",
        value_fn=lambda s: s.remaining_time,
    ),
    PrintOpsSensorDescription(
        key="current_print",
        translation_key="current_print",
        icon="mdi:file-document-outline",
        value_fn=lambda s: s.subtask_name or s.gcode_file,
        attrs_fn=lambda s: {
            "plate_id": s.current_plate_id,
            "archive_id": s.current_archive_id,
            "run_id": s.current_run_id,
        },
    ),
    PrintOpsSensorDescription(
        key="nozzle_temp",
        translation_key="nozzle_temp",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_temp("nozzle"),
        available_fn=_has_temp("nozzle"),
    ),
    PrintOpsSensorDescription(
        key="nozzle_target",
        translation_key="nozzle_target",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_temp("nozzle_target"),
        available_fn=_has_temp("nozzle_target"),
    ),
    PrintOpsSensorDescription(
        key="bed_temp",
        translation_key="bed_temp",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_temp("bed"),
        available_fn=_has_temp("bed"),
    ),
    PrintOpsSensorDescription(
        key="bed_target",
        translation_key="bed_target",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_temp("bed_target"),
        available_fn=_has_temp("bed_target"),
    ),
    PrintOpsSensorDescription(
        key="chamber_temp",
        translation_key="chamber_temp",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_temp("chamber"),
        available_fn=_has_temp("chamber"),
    ),
    PrintOpsSensorDescription(
        key="chamber_target",
        translation_key="chamber_target",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=_temp("chamber_target"),
        available_fn=_has_temp("chamber_target"),
    ),
    PrintOpsSensorDescription(
        key="active_nozzle",
        translation_key="active_nozzle",
        icon="mdi:printer-3d-nozzle",
        value_fn=lambda s: "left" if s.active_extruder == 1 else "right" if s.active_extruder == 0 else None,
        available_fn=lambda s: s.active_extruder is not None,
    ),
    PrintOpsSensorDescription(
        key="active_tray",
        translation_key="active_tray",
        icon="mdi:alpha-s-circle-outline",
        value_fn=lambda s: s.tray_now,
        available_fn=lambda s: s.tray_now is not None,
        attrs_fn=lambda s: {"expected_tray": s.expected_tray, "previous_tray": s.previous_tray},
    ),
    PrintOpsSensorDescription(
        key="next_pause",
        translation_key="next_pause",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        icon="mdi:timer-sand",
        value_fn=lambda s: (s.next_pause or {}).get("minutes"),
        available_fn=lambda s: bool(s.next_pause),
        attrs_fn=lambda s: {"layer": (s.next_pause or {}).get("layer")},
    ),
    PrintOpsSensorDescription(
        key="printable_objects",
        translation_key="printable_objects",
        icon="mdi:cube-outline",
        value_fn=lambda s: s.printable_objects_count or None,
        available_fn=lambda s: bool(s.printable_objects_count),
    ),
    PrintOpsSensorDescription(
        key="left_aux_fan_speed",
        translation_key="left_aux_fan_speed",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:fan",
        value_fn=lambda s: s.left_aux_fan_speed,
        available_fn=lambda s: s.left_aux_fan_speed is not None,
    ),
    PrintOpsSensorDescription(
        key="cooling_fan_speed",
        translation_key="cooling_fan_speed",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:fan",
        value_fn=lambda s: s.cooling_fan_speed,
        available_fn=lambda s: s.cooling_fan_speed is not None,
    ),
    PrintOpsSensorDescription(
        key="aux_fan_speed",
        translation_key="aux_fan_speed",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:fan-chevron-up",
        value_fn=lambda s: s.big_fan1_speed,
        available_fn=lambda s: s.big_fan1_speed is not None,
    ),
    PrintOpsSensorDescription(
        key="chamber_fan_speed",
        translation_key="chamber_fan_speed",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:fan",
        value_fn=lambda s: s.big_fan2_speed,
        available_fn=lambda s: s.big_fan2_speed is not None,
    ),
    PrintOpsSensorDescription(
        key="heatbreak_fan_speed",
        translation_key="heatbreak_fan_speed",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:fan",
        value_fn=lambda s: s.heatbreak_fan_speed,
        available_fn=lambda s: s.heatbreak_fan_speed is not None,
    ),
    PrintOpsSensorDescription(
        key="wifi_signal",
        translation_key="wifi_signal",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
        value_fn=lambda s: s.wifi_signal,
    ),
    PrintOpsSensorDescription(
        key="hms_errors",
        translation_key="hms_errors",
        icon="mdi:alert-circle-outline",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: len(s.hms_errors),
        attrs_fn=lambda s: {
            "errors": [
                {
                    "code": err.get("code"),
                    "description": err.get("description"),
                    "severity": err.get("severity"),
                    "full_code": err.get("full_code"),
                }
                for err in s.hms_errors
            ]
        },
    ),
    PrintOpsSensorDescription(
        key="layer",
        translation_key="layer",
        icon="mdi:layers",
        value_fn=lambda s: s.layer_num,
        attrs_fn=lambda s: {"total_layers": s.total_layers},
    ),
)


NOZZLE_2_SENSORS: tuple[PrintOpsSensorDescription, ...] = (
    PrintOpsSensorDescription(
        key="nozzle_2_temp",
        translation_key="nozzle_2_temp",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_temp("nozzle_2"),
        available_fn=_has_temp("nozzle_2"),
    ),
    PrintOpsSensorDescription(
        key="nozzle_2_target",
        translation_key="nozzle_2_target",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_temp("nozzle_2_target"),
        available_fn=_has_temp("nozzle_2_target"),
    ),
)


class PrintOpsPrinterSensor(PrintOpsPrinterEntity, SensorEntity):
    """A printer sensor."""

    entity_description: PrintOpsSensorDescription

    def __init__(
        self,
        coordinator: PrintOpsDataUpdateCoordinator,
        printer_id: int,
        description: PrintOpsSensorDescription,
    ) -> None:
        super().__init__(coordinator, printer_id)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{printer_id}_{description.key}"

    @property
    def native_value(self) -> Any:
        status = self.status
        if status is None:
            return None
        return self.entity_description.value_fn(status)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        status = self.status
        if status is None or self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(status)

    @property
    def available(self) -> bool:
        # The base class already requires a connected status.
        status = self.status
        return super().available and self.entity_description.available_fn(status)


class PrintOpsQueueSensor(PrintOpsHubEntity, SensorEntity):
    """Number of pending queue entries across all printers."""

    entity_description = SensorEntityDescription(
        key="queue_pending",
        translation_key="queue_pending",
        icon="mdi:format-list-numbered",
        state_class=SensorStateClass.MEASUREMENT,
    )

    def __init__(self, coordinator: PrintOpsDataUpdateCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_queue_pending"

    @property
    def native_value(self) -> int:
        return len(self.coordinator.data.pending_queue)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "printing": sum(1 for i in self.coordinator.data.queue if i.status == "printing"),
            "total": len(self.coordinator.data.queue),
        }


class PrintOpsNextQueueSensor(PrintOpsHubEntity, SensorEntity):
    """Name, ID and waiting reason of the next pending queue item."""

    entity_description = SensorEntityDescription(
        key="next_queue_item",
        translation_key="next_queue_item",
        icon="mdi:playlist-play",
    )

    def __init__(self, coordinator: PrintOpsDataUpdateCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_next_queue_item"

    @property
    def native_value(self) -> Any:
        item = self.coordinator.data.next_queue_item
        if item is None:
            return None
        return item.name or str(item.id)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        item = self.coordinator.data.next_queue_item
        if item is None:
            return {}
        return {
            "id": item.id,
            "waiting_reason": item.waiting_reason,
            "printer_id": item.printer_id,
            "status": item.status,
        }


class PrintOpsNozzleSensor(PrintOpsPrinterEntity, SensorEntity):
    """Static info sensor for one nozzle (type and diameter)."""

    def __init__(
        self,
        coordinator: PrintOpsDataUpdateCoordinator,
        printer_id: int,
        nozzle_index: int,
    ) -> None:
        super().__init__(coordinator, printer_id)
        self._nozzle_index = nozzle_index
        self._attr_translation_key = "nozzle_info"
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{printer_id}_nozzle_{nozzle_index}"
        self._attr_name = f"Nozzle {nozzle_index + 1}"
        self._attr_icon = "mdi:printer-3d-nozzle"

    @property
    def native_value(self) -> Any:
        status = self.status
        if status is None or self._nozzle_index >= len(status.nozzles):
            return None
        return status.nozzles[self._nozzle_index].get("nozzle_type") or "unknown"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        status = self.status
        if status is None or self._nozzle_index >= len(status.nozzles):
            return {}
        nozzle = status.nozzles[self._nozzle_index]
        return {"diameter": nozzle.get("nozzle_diameter")}

    @property
    def available(self) -> bool:
        # The base class already requires a connected status.
        status = self.status
        return super().available and self._nozzle_index < len(status.nozzles)


class PrintOpsStatsSensor(PrintOpsHubEntity, SensorEntity):
    """One aggregated statistic from GET /archives/stats (all time)."""

    def __init__(
        self,
        coordinator: PrintOpsDataUpdateCoordinator,
        translation_key: str,
        value_fn,
        attrs_fn=None,
        device_class: SensorDeviceClass | None = None,
        unit: str | None = None,
    ) -> None:
        super().__init__(coordinator)
        self._attr_translation_key = translation_key
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{translation_key}"
        self._value_fn = value_fn
        self._attrs_fn = attrs_fn
        if device_class is not None:
            self._attr_device_class = device_class
        if unit is not None:
            self._attr_native_unit_of_measurement = unit

    @property
    def native_value(self) -> Any:
        stats = self.coordinator.data.stats
        if stats is None:
            return None
        return self._value_fn(stats)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        stats = self.coordinator.data.stats
        if stats is None or self._attrs_fn is None:
            return {}
        return self._attrs_fn(stats)

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.stats is not None


class PrintOpsEnergyTodaySensor(PrintOpsHubEntity, SensorEntity):
    """Smart-plug energy consumed today (kWh) with cost attribute."""

    _attr_translation_key = "energy_today"
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(self, coordinator: PrintOpsDataUpdateCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_energy_today"

    @property
    def native_value(self) -> Any:
        today = self.coordinator.data.energy_today
        if today is None:
            return None
        return today.get("kwh")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        today = self.coordinator.data.energy_today
        if today is None:
            return {}
        return {"cost": today.get("cost")}

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.energy_today is not None


class PrintOpsMaintenanceSensor(PrintOpsPrinterEntity, SensorEntity):
    """A slowly-updated per-printer count from the maintenance overview."""

    entity_description: PrintOpsMaintenanceDescription

    def __init__(
        self,
        coordinator: PrintOpsDataUpdateCoordinator,
        printer_id: int,
        description: PrintOpsMaintenanceDescription,
    ) -> None:
        super().__init__(coordinator, printer_id)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{printer_id}_{description.key}"

    @property
    def native_value(self) -> Any:
        entry = next(
            (m for m in self.coordinator.data.maintenance if m.printer_id == self._printer_id), None
        )
        if entry is None:
            return None
        return self.entity_description.value_fn(entry)


class PrintOpsPlugPowerSensor(PrintOpsPlugEntity, SensorEntity):
    """Current power draw of a smart plug."""

    entity_description = SensorEntityDescription(
        key="plug_power",
        translation_key="plug_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
    )

    def __init__(self, coordinator: PrintOpsDataUpdateCoordinator, plug_id: int) -> None:
        super().__init__(coordinator, plug_id)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_plug_{plug_id}_power"

    @property
    def plug_status(self) -> Any:
        return self.coordinator.data.plug_statuses.get(self._plug_id)

    @property
    def native_value(self) -> Any:
        status = self.plug_status
        if status is None or status.energy is None:
            return None
        return status.energy.power

    @property
    def available(self) -> bool:
        return super().available and self.plug_status is not None


class PrintOpsPlugEnergySensor(PrintOpsPlugEntity, SensorEntity):
    """Energy counters of a smart plug (today or total, in kWh)."""

    def __init__(
        self,
        coordinator: PrintOpsDataUpdateCoordinator,
        plug_id: int,
        description: SensorEntityDescription,
    ) -> None:
        super().__init__(coordinator, plug_id)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_plug_{plug_id}_{description.key}"

    @property
    def plug_status(self) -> Any:
        return self.coordinator.data.plug_statuses.get(self._plug_id)

    @property
    def native_value(self) -> Any:
        status = self.plug_status
        if status is None or status.energy is None:
            return None
        if self.entity_description.key == "plug_energy_today":
            return status.energy.today
        return status.energy.total

    @property
    def available(self) -> bool:
        return super().available and self.plug_status is not None


class PrintOpsAmsSensor(PrintOpsAmsDeviceEntity, SensorEntity):
    """A sensor on one AMS unit of a printer."""

    entity_description: PrintOpsSensorDescription

    def __init__(
        self,
        coordinator: PrintOpsDataUpdateCoordinator,
        printer_id: int,
        unit_id: int,
        description: PrintOpsSensorDescription,
    ) -> None:
        super().__init__(coordinator, printer_id, unit_id)
        self.entity_description = description
        self._attr_unique_id = (
            f"{coordinator.config_entry.entry_id}_{printer_id}_ams_{unit_id}_{description.key}"
        )

    def _unit(self) -> Any:
        status = self.status
        if status is None:
            return None
        for unit in status.ams:
            if unit.id == self._unit_id:
                return unit
        return None

    @property
    def native_value(self) -> Any:
        unit = self._unit()
        if unit is None:
            return None
        return self.entity_description.value_fn(unit)

    @property
    def available(self) -> bool:
        return super().available and self._unit() is not None


def _tray_attributes(tray: Any) -> dict[str, Any]:
    """Attributes shared by AMS slot, external spool and active tray sensors."""
    attrs: dict[str, Any] = {
        "color": tray.color,
        "remaining": tray.remain,
        "filament": tray.sub_brand,
    }
    optional = {
        "filament_id": tray.tray_id_name,
        "preset_id": tray.tray_info_idx,
        "tag_uid": tray.tag_uid,
        "tray_uuid": tray.tray_uuid,
        "nozzle_temp_min": tray.nozzle_temp_min,
        "nozzle_temp_max": tray.nozzle_temp_max,
        "drying_temp": tray.drying_temp,
        "drying_time": tray.drying_time,
    }
    for key, value in optional.items():
        if value is not None:
            attrs[key] = value
    if tray.state is not None:
        attrs["tray_state"] = tray.state
    return attrs


class PrintOpsAmsSlotSensor(PrintOpsAmsDeviceEntity, SensorEntity):
    """Filament type and attributes of one AMS slot."""

    _attr_icon = "mdi:alpha-s-circle-outline"

    def __init__(
        self,
        coordinator: PrintOpsDataUpdateCoordinator,
        printer_id: int,
        unit_id: int,
        tray_id: int,
    ) -> None:
        super().__init__(coordinator, printer_id, unit_id)
        self._tray_id = tray_id
        self._attr_unique_id = (
            f"{coordinator.config_entry.entry_id}_{printer_id}_ams_{unit_id}_slot_{tray_id}"
        )
        self._attr_name = f"Slot {tray_id + 1}"

    def _tray(self) -> Any:
        status = self.status
        if status is None:
            return None
        for unit in status.ams:
            if unit.id == self._unit_id:
                for tray in unit.trays:
                    if tray.id == self._tray_id:
                        return tray
        return None

    @property
    def native_value(self) -> Any:
        tray = self._tray()
        if tray is None:
            return None
        return tray.type or "empty"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        tray = self._tray()
        if tray is None:
            return {}
        return _tray_attributes(tray)


class PrintOpsExternalSpoolSensor(PrintOpsPrinterEntity, SensorEntity):
    """Filament type and attributes of one external spool (vt_tray)."""

    _attr_icon = "mdi:alpha-s-circle-outline"

    def __init__(
        self,
        coordinator: PrintOpsDataUpdateCoordinator,
        printer_id: int,
        spool_index: int,
    ) -> None:
        super().__init__(coordinator, printer_id)
        self._spool_index = spool_index
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{printer_id}_external_spool_{spool_index}"
        self._attr_name = f"External spool {spool_index + 1}"

    def _tray(self) -> Any:
        status = self.status
        if status is None or self._spool_index >= len(status.vt_tray):
            return None
        return status.vt_tray[self._spool_index]

    @property
    def native_value(self) -> Any:
        tray = self._tray()
        if tray is None:
            return None
        return tray.type or "empty"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        tray = self._tray()
        if tray is None:
            return {}
        return _tray_attributes(tray)


class PrintOpsLastPrintSensor(PrintOpsPrinterEntity, SensorEntity):
    """Name and details of the printer's most recent completed print."""

    _attr_translation_key = "last_print"
    _attr_icon = "mdi:file-check"

    def __init__(self, coordinator: PrintOpsDataUpdateCoordinator, printer_id: int) -> None:
        super().__init__(coordinator, printer_id)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{printer_id}_last_print"

    def _last_print(self) -> PrinterLastPrint | None:
        return self.coordinator.data.last_prints.get(self._printer_id)

    @property
    def available(self) -> bool:
        return super().available and self._last_print() is not None

    @property
    def native_value(self) -> Any:
        last_print = self._last_print()
        if last_print is None:
            return None
        return last_print.print_name or last_print.filename

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        last_print = self._last_print()
        if last_print is None:
            return {}
        attrs: dict[str, Any] = {
            "archive_id": last_print.archive_id,
            "run_id": last_print.run_id,
            "filename": last_print.filename,
            "completed_at": last_print.completed_at,
        }
        stats = self.coordinator.data.stats or {}
        prints_by_printer = stats.get("prints_by_printer") or {}
        if str(self._printer_id) in prints_by_printer:
            attrs["prints"] = prints_by_printer[str(self._printer_id)]
        return {key: value for key, value in attrs.items() if value is not None}


AMS_SENSORS: tuple[PrintOpsSensorDescription, ...] = (
    PrintOpsSensorDescription(
        key="humidity",
        translation_key="ams_humidity",
        native_unit_of_measurement=PERCENTAGE,
        icon="mdi:water-percent",
        value_fn=lambda unit: unit.humidity,
    ),
    PrintOpsSensorDescription(
        key="temperature",
        translation_key="ams_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda unit: unit.temperature,
    ),
    PrintOpsSensorDescription(
        key="dry_time",
        translation_key="ams_dry_time",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        icon="mdi:tumble-dryer",
        value_fn=lambda unit: unit.dry_time or None,
    ),
    PrintOpsSensorDescription(
        key="dry_status",
        translation_key="ams_dry_status",
        icon="mdi:tumble-dryer",
        value_fn=lambda unit: unit.dry_status,
    ),
    PrintOpsSensorDescription(
        key="dry_target_temp",
        translation_key="ams_dry_target_temp",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=lambda unit: unit.dry_target_temp,
    ),
)


MAINTENANCE_SENSORS: tuple[PrintOpsMaintenanceDescription, ...] = (
    PrintOpsMaintenanceDescription(
        key="maintenance_due",
        translation_key="maintenance_due",
        icon="mdi:wrench-check",
        value_fn=lambda m: m.due_count,
    ),
    PrintOpsMaintenanceDescription(
        key="maintenance_warning",
        translation_key="maintenance_warning",
        icon="mdi:wrench-clock",
        value_fn=lambda m: m.warning_count,
    ),
)

STATS_SENSORS: tuple[tuple[str, Any, Any, Any, str | None], ...] = (
    ("stats_total_prints", lambda s: s.get("total_prints"), lambda s: {
        "cancelled": s.get("cancelled_prints"),
        "unconfirmed": s.get("unconfirmed_prints"),
    }, None, None),
    ("stats_successful_prints", lambda s: s.get("successful_prints"), None, None, None),
    ("stats_failed_prints", lambda s: s.get("failed_prints"), None, None, None),
    ("stats_print_time", lambda s: s.get("total_print_time_hours"), None, SensorDeviceClass.DURATION, UnitOfTime.HOURS),
    ("stats_filament_used", lambda s: (s.get("total_filament_grams") or 0) / 1000, None, None, UnitOfMass.KILOGRAMS),
    ("stats_energy", lambda s: s.get("total_energy_kwh"), lambda s: {"cost": s.get("total_energy_cost")},
     SensorDeviceClass.ENERGY, UnitOfEnergy.KILO_WATT_HOUR),
    ("stats_cost", lambda s: s.get("total_cost"), None, None, "EUR"),
)


PLUG_ENERGY_SENSORS: tuple[SensorEntityDescription, ...] = (    SensorEntityDescription(
        key="plug_energy_today",
        translation_key="plug_energy_today",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:counter",
    ),
    SensorEntityDescription(
        key="plug_energy_total",
        translation_key="plug_energy_total",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:counter",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PrintOpsConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up PrintOps sensors."""
    coordinator = entry.runtime_data
    entities: list[CoordinatorEntity] = [
        PrintOpsQueueSensor(coordinator),
        PrintOpsNextQueueSensor(coordinator),
    ]

    def build(known_entities: set[str]) -> list[CoordinatorEntity]:
        new: list[CoordinatorEntity] = []

        def _add_sensor(unique_id: str, factory: partial[CoordinatorEntity]) -> None:
            if unique_id not in known_entities:
                known_entities.add(unique_id)
                new.append(factory())

        for printer_id in coordinator.data.printers:
            status = coordinator.data.statuses.get(printer_id)
            _add_sensor(
                f"{printer_id}_last_print",
                partial(PrintOpsLastPrintSensor, coordinator, printer_id),
            )
            for description in PRINTER_SENSORS:
                _add_sensor(
                    f"{printer_id}_{description.key}",
                    partial(PrintOpsPrinterSensor, coordinator, printer_id, description),
                )
            for description in MAINTENANCE_SENSORS:
                _add_sensor(
                    f"{printer_id}_{description.key}",
                    partial(PrintOpsMaintenanceSensor, coordinator, printer_id, description),
                )
            if status is not None and ("nozzle_2" in status.temperatures or "nozzle_2_target" in status.temperatures):
                for description in NOZZLE_2_SENSORS:
                    _add_sensor(
                        f"{printer_id}_{description.key}",
                        partial(PrintOpsPrinterSensor, coordinator, printer_id, description),
                    )
            if status is not None:
                for spool_index in range(len(status.vt_tray)):
                    _add_sensor(
                        f"{printer_id}_external_spool_{spool_index}",
                        partial(PrintOpsExternalSpoolSensor, coordinator, printer_id, spool_index),
                    )
                for nozzle_index in range(len(status.nozzles)):
                    _add_sensor(
                        f"{printer_id}_nozzle_{nozzle_index}",
                        partial(PrintOpsNozzleSensor, coordinator, printer_id, nozzle_index),
                    )
            for unit in status.ams if status else []:
                for description in AMS_SENSORS:
                    _add_sensor(
                        f"{printer_id}_ams_{unit.id}_{description.key}",
                        partial(PrintOpsAmsSensor, coordinator, printer_id, unit.id, description),
                    )
                for tray in unit.trays:
                    _add_sensor(
                        f"{printer_id}_ams_{unit.id}_slot_{tray.id}",
                        partial(PrintOpsAmsSlotSensor, coordinator, printer_id, unit.id, tray.id),
                    )
        for plug in coordinator.data.plugs:
            _add_sensor(
                f"plug_{plug.id}_power",
                partial(PrintOpsPlugPowerSensor, coordinator, plug.id),
            )
            for description in PLUG_ENERGY_SENSORS:
                _add_sensor(
                    f"plug_{plug.id}_{description.key}",
                    partial(PrintOpsPlugEnergySensor, coordinator, plug.id, description),
                )

        for translation_key, value_fn, attrs_fn, device_class, unit in STATS_SENSORS:
            _add_sensor(
                translation_key,
                partial(
                    PrintOpsStatsSensor, coordinator, translation_key, value_fn, attrs_fn, device_class, unit
                ),
            )
        _add_sensor(
            "energy_today",
            partial(PrintOpsEnergyTodaySensor, coordinator),
        )
        return new

    setup_coordinator_entities(entry, async_add_entities, build)
    async_add_entities(entities)
