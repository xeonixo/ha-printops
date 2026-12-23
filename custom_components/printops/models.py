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

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> AmsTray:
        return cls(
            id=data.get("id", 0),
            type=data.get("tray_type"),
            color=data.get("tray_color"),
            remain=data.get("remain"),
            sub_brand=data.get("tray_sub_brands"),
        )


@dataclass(frozen=True)
class AmsUnit:
    """One AMS unit as reported inside PrinterStatus.ams."""

    id: int
    humidity: int | None
    temperature: float | None
    dry_time: int | None
    is_ams_ht: bool
    trays: list[AmsTray]

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> AmsUnit:
        return cls(
            id=data["id"],
            humidity=data.get("humidity"),
            temperature=data.get("temp"),
            dry_time=data.get("dry_time"),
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
        )


@dataclass(frozen=True)
class QueueItem:
    """A queue entry as returned by GET /api/v1/queue/."""

    id: int
    printer_id: int | None
    status: str

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> QueueItem:
        return cls(
            id=data["id"],
            printer_id=data.get("printer_id"),
            status=data.get("status", "pending"),
        )


@dataclass(frozen=True)
class SmartPlug:
    """A smart plug as returned by GET /api/v1/smart-plugs/."""

    id: int
    name: str
    printer_id: int | None
    last_state: str | None

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> SmartPlug:
        return cls(
            id=data["id"],
            name=data["name"],
            printer_id=data.get("printer_id"),
            last_state=data.get("last_state"),
        )


@dataclass
class PrintOpsData:
    """Aggregated state for one coordinator refresh."""

    printers: dict[int, Printer] = field(default_factory=dict)
    statuses: dict[int, PrinterStatus] = field(default_factory=dict)
    queue: list[QueueItem] = field(default_factory=list)
    plugs: list[SmartPlug] = field(default_factory=list)

    @property
    def pending_queue(self) -> list[QueueItem]:
        return [item for item in self.queue if item.status == "pending"]
