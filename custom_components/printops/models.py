"""Typed data models for the PrintOps API."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Printer:
    """A printer as returned by GET /api/v1/printers/."""

    id: int
    name: str
    serial_number: str
    model: str | None
    firmware_version: str | None
    nozzle_count: int

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> Printer:
        return cls(
            id=data["id"],
            name=data["name"],
            serial_number=data["serial_number"],
            model=data.get("model"),
            firmware_version=data.get("firmware_version"),
            nozzle_count=data.get("nozzle_count", 1),
        )


@dataclass(frozen=True)
class AmsTray:
    """One AMS slot as reported inside PrinterStatus.ams."""

    id: int
    type: str | None
    color: str | None
    remain: int | None
    sub_brand: str | None
    tray_id_name: str | None
    tray_info_idx: str | None
    tag_uid: str | None
    tray_uuid: str | None
    state: int | None
    nozzle_temp_min: int | None
    nozzle_temp_max: int | None
    drying_temp: int | None
    drying_time: int | None

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> AmsTray:
        return cls(
            id=data.get("id", 0),
            type=data.get("tray_type"),
            color=data.get("tray_color"),
            remain=data.get("remain"),
            sub_brand=data.get("tray_sub_brands"),
            tray_id_name=data.get("tray_id_name"),
            tray_info_idx=data.get("tray_info_idx"),
            tag_uid=data.get("tag_uid"),
            tray_uuid=data.get("tray_uuid"),
            state=data.get("state"),
            nozzle_temp_min=data.get("nozzle_temp_min"),
            nozzle_temp_max=data.get("nozzle_temp_max"),
            drying_temp=data.get("drying_temp"),
            drying_time=data.get("drying_time"),
        )


@dataclass(frozen=True)
class AmsUnit:
    """One AMS unit as reported inside PrinterStatus.ams."""

    id: int
    humidity: int | None
    temperature: float | None
    dry_time: int | None
    dry_status: int | None
    dry_target_temp: int | None
    is_ams_ht: bool
    trays: list[AmsTray]

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> AmsUnit:
        return cls(
            id=data.get("id", 0),
            humidity=data.get("humidity"),
            temperature=data.get("temp"),
            dry_time=data.get("dry_time"),
            dry_status=data.get("dry_status"),
            dry_target_temp=data.get("dry_target_temp"),
            is_ams_ht=bool(data.get("is_ams_ht", False)),
            trays=[AmsTray.from_api(t) for t in data.get("tray") or []],
        )


@dataclass(frozen=True)
class PrinterStatus:
    """Live status as returned by GET /api/v1/printers/{id}/status."""

    printer_id: int
    connected: bool
    state: str | None
    progress: float | None
    remaining_time: int | None
    gcode_file: str | None
    subtask_name: str | None
    temperatures: dict[str, Any]
    wifi_signal: int | None
    door_open: bool
    chamber_light: bool
    sdcard: bool
    timelapse: bool
    hms_errors: list[dict[str, Any]]
    layer_num: int | None
    total_layers: int | None
    stage_name: str | None
    ams: list[AmsUnit]
    vt_tray: list[AmsTray]
    awaiting_plate_clear: bool
    speed_level: int | None
    cooling_fan_speed: int | None
    big_fan1_speed: int | None
    big_fan2_speed: int | None
    heatbreak_fan_speed: int | None
    left_aux_fan_speed: int | None
    active_extruder: int | None
    tray_now: int | None
    expected_tray: int | None
    previous_tray: int | None
    ams_filament_backup: bool | None
    airduct_mode: str | None
    ipcam: bool
    wired_network: bool | None
    next_pause: dict[str, Any] | None
    queue_preheat: dict[str, Any] | None
    control_connection: dict[str, Any] | None
    nozzles: list[dict[str, Any]]
    current_plate_id: int | None
    current_archive_id: int | None
    current_run_id: int | None
    printable_objects_count: int

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> PrinterStatus:
        return cls(
            printer_id=data["id"],
            connected=bool(data.get("connected", False)),
            state=data.get("state"),
            progress=data.get("progress"),
            remaining_time=data.get("remaining_time"),
            gcode_file=data.get("gcode_file"),
            subtask_name=data.get("subtask_name"),
            temperatures=data.get("temperatures") or {},
            wifi_signal=data.get("wifi_signal"),
            door_open=bool(data.get("door_open", False)),
            chamber_light=bool(data.get("chamber_light", False)),
            sdcard=bool(data.get("sdcard", False)),
            timelapse=bool(data.get("timelapse", False)),
            hms_errors=data.get("hms_errors") or [],
            layer_num=data.get("layer_num"),
            total_layers=data.get("total_layers"),
            stage_name=data.get("stg_cur_name"),
            ams=[AmsUnit.from_api(u) for u in data.get("ams") or []],
            vt_tray=[AmsTray.from_api(t) for t in data.get("vt_tray") or []],
            awaiting_plate_clear=bool(data.get("awaiting_plate_clear", False)),
            speed_level=data.get("speed_level"),
            cooling_fan_speed=data.get("cooling_fan_speed"),
            big_fan1_speed=data.get("big_fan1_speed"),
            big_fan2_speed=data.get("big_fan2_speed"),
            heatbreak_fan_speed=data.get("heatbreak_fan_speed"),
            active_extruder=data.get("active_extruder"),
            tray_now=data.get("tray_now"),
            left_aux_fan_speed=data.get("left_aux_fan_speed"),
            expected_tray=data.get("expected_tray"),
            previous_tray=data.get("previous_tray"),
            ams_filament_backup=data.get("ams_filament_backup"),
            airduct_mode=data.get("airduct_mode"),
            ipcam=bool(data.get("ipcam", False)),
            wired_network=data.get("wired_network"),
            next_pause=data.get("next_pause"),
            queue_preheat=data.get("queue_preheat"),
            control_connection=data.get("control_connection"),
            nozzles=list(data.get("nozzles") or []),
            current_plate_id=data.get("current_plate_id"),
            current_archive_id=data.get("current_archive_id"),
            current_run_id=data.get("current_run_id"),
            printable_objects_count=data.get("printable_objects_count", 0),
        )


@dataclass(frozen=True)
class QueueItem:
    """A queue entry as returned by GET /api/v1/queue/."""

    id: int
    printer_id: int | None
    status: str
    name: str | None
    waiting_reason: str | None

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> QueueItem:
        return cls(
            id=data["id"],
            printer_id=data.get("printer_id"),
            status=data.get("status", "pending"),
            name=data.get("archive_name"),
            waiting_reason=data.get("waiting_reason"),
        )


@dataclass(frozen=True)
class SmartPlug:
    """A smart plug as returned by GET /api/v1/smart-plugs/."""

    id: int
    name: str
    printer_id: int | None
    last_state: str | None
    plug_type: str
    controls_printer_power: bool

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> SmartPlug:
        return cls(
            id=data["id"],
            name=data["name"],
            printer_id=data.get("printer_id"),
            last_state=data.get("last_state"),
            plug_type=data.get("plug_type", "tasmota"),
            controls_printer_power=bool(data.get("controls_printer_power", False)),
        )


@dataclass(frozen=True)
class PlugEnergy:
    """Energy data from GET /api/v1/smart-plugs/{id}/status."""

    power: float | None
    today: float | None
    total: float | None

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> PlugEnergy:
        return cls(
            power=data.get("power"),
            today=data.get("today"),
            total=data.get("total"),
        )


@dataclass(frozen=True)
class PlugStatus:
    """Status of one smart plug as returned by GET /smart-plugs/{id}/status."""

    plug_id: int
    state: str | None
    reachable: bool
    energy: PlugEnergy | None

    @classmethod
    def from_api(cls, plug_id: int, data: dict[str, Any]) -> PlugStatus:
        energy = data.get("energy")
        return cls(
            plug_id=plug_id,
            state=data.get("state"),
            reachable=bool(data.get("reachable", False)),
            energy=PlugEnergy.from_api(energy) if energy else None,
        )


@dataclass(frozen=True)
class MaintenanceOverview:
    """One entry of GET /api/v1/maintenance/overview."""

    printer_id: int
    due_count: int
    warning_count: int

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> MaintenanceOverview:
        return cls(
            printer_id=data["printer_id"],
            due_count=data.get("due_count", 0),
            warning_count=data.get("warning_count", 0),
        )


@dataclass(frozen=True)
class FirmwareUpdate:
    """One entry of GET /api/v1/firmware/updates."""

    printer_id: int
    printer_name: str
    current_version: str | None
    latest_version: str | None
    update_available: bool

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> FirmwareUpdate:
        return cls(
            printer_id=data["printer_id"],
            printer_name=data.get("printer_name", ""),
            current_version=data.get("current_version"),
            latest_version=data.get("latest_version"),
            update_available=bool(data.get("update_available", False)),
        )


@dataclass(frozen=True)
class PrinterLastPrint:
    """The most recent completed print of one printer."""

    printer_id: int
    archive_id: int | None
    run_id: int | None
    filename: str | None
    print_name: str | None
    completed_at: str | None

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> PrinterLastPrint:
        return cls(
            printer_id=data.get("printer_id", 0),
            archive_id=data.get("archive_id"),
            run_id=data.get("run_id"),
            filename=data.get("filename"),
            print_name=data.get("print_name"),
            completed_at=data.get("completed_at"),
        )


@dataclass
class PrintOpsData:
    """Aggregated state for one coordinator refresh."""

    printers: dict[int, Printer] = field(default_factory=dict)
    statuses: dict[int, PrinterStatus] = field(default_factory=dict)
    queue: list[QueueItem] = field(default_factory=list)
    plugs: list[SmartPlug] = field(default_factory=list)
    plug_statuses: dict[int, PlugStatus] = field(default_factory=dict)
    maintenance: list[MaintenanceOverview] = field(default_factory=list)
    firmware: list[FirmwareUpdate] = field(default_factory=list)
    stats: dict[str, Any] | None = None
    energy_today: dict[str, Any] | None = None
    camera_statuses: dict[int, dict[str, Any]] = field(default_factory=dict)
    last_prints: dict[int, PrinterLastPrint] = field(default_factory=dict)

    @property
    def pending_queue(self) -> list[QueueItem]:
        return [item for item in self.queue if item.status == "pending"]

    @property
    def next_queue_item(self) -> QueueItem | None:
        """The first pending queue entry, or None when the queue is idle."""
        return next(iter(self.pending_queue), None)
