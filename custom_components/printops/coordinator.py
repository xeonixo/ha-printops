"""Data update coordinator for PrintOps."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import PrintOpsAuthError, PrintOpsClient, PrintOpsConnectionError, PrintOpsError
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN
from .models import PrinterLastPrint, PrinterStatus, PrintOpsData

_LOGGER = logging.getLogger(__name__)

MAINTENANCE_REFRESH_INTERVAL = 10


def event_signal(entry_id: str) -> str:
    """Dispatcher signal for one config entry's printer events.

    Scoped per entry so two PrintOps instances whose printers share
    server-local IDs never fire each other's event entities.
    """
    return f"{DOMAIN}_event_{entry_id}"


FILAMENT_LOW_REMAIN = 20


class PrintOpsDataUpdateCoordinator(DataUpdateCoordinator[PrintOpsData]):
    """Poll printers, statuses, queue and plugs from one PrintOps instance.

    A WebSocket pushes status updates between polls; this coordinator remains
    the fallback and the source for everything the WebSocket does not carry.
    """

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: PrintOpsClient) -> None:
        self.client = client
        self.hub_device_id: str | None = None
        self._tick = 0
        self.event_signal = event_signal(entry.entry_id)
        interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=interval),
        )
        self.config_entry = entry

    async def _async_update_data(self) -> PrintOpsData:
        try:
            data = await self.client.async_fetch_all()
        except PrintOpsAuthError as err:
            raise ConfigEntryAuthFailed(err) from err
        except PrintOpsConnectionError as err:
            raise UpdateFailed(str(err)) from err
        except PrintOpsError as err:
            raise UpdateFailed(str(err)) from err

        self._tick += 1
        if self._tick == 1 or self._tick % MAINTENANCE_REFRESH_INTERVAL == 0:
            data.maintenance = await self._async_fetch_quietly(
                "maintenance", self.client.async_get_maintenance_overview, default=[]
            )
            data.firmware = await self._async_fetch_quietly(
                "firmware updates", self.client.async_get_firmware_updates, default=[]
            )
            data.stats = await self._async_fetch_quietly(
                "print statistics", self.client.async_get_archive_stats, default=None
            )
            data.last_prints = {
                p.printer_id: p
                for p in (
                    PrinterLastPrint.from_api(item)
                    for item in await self._async_fetch_quietly(
                        "last prints", self.client.async_get_last_prints, default=[]
                    )
                )
            }
            data.energy_today = await self._async_fetch_energy_today()
            data.camera_statuses = await self._async_fetch_camera_statuses(data.printers)
        else:
            previous = self.data
            data.maintenance = previous.maintenance if previous else []
            data.firmware = previous.firmware if previous else []
            data.stats = previous.stats if previous else None
            data.last_prints = previous.last_prints if previous else {}
            data.energy_today = previous.energy_today if previous else None
            data.camera_statuses = previous.camera_statuses if previous else {}

        if self.data is not None:
            for printer_id, new_status in data.statuses.items():
                old_status = self.data.statuses.get(printer_id)
                if old_status is not None:
                    self.async_dispatch_status_events(printer_id, old_status, new_status)
        return data

    def _tray_remain(self, status: PrinterStatus, unit_id: int | None, tray_id: int) -> int | None:
        """Find a tray's remaining percentage (unit_id None = external spool)."""
        if unit_id is None:
            trays = status.vt_tray
        else:
            unit = next((u for u in status.ams if u.id == unit_id), None)
            trays = unit.trays if unit else []
        tray = next((t for t in trays if t.id == tray_id), None)
        return tray.remain if tray else None

    def _detect_status_events(self, old: PrinterStatus, new: PrinterStatus) -> list[tuple[str, dict]]:
        """Derive printer_error and filament_low events from a status transition."""
        events: list[tuple[str, dict]] = []
        if len(new.hms_errors) > len(old.hms_errors):
            error = new.hms_errors[-1]
            events.append(
                (
                    "printer_error",
                    {key: error.get(key) for key in ("code", "description", "severity", "full_code")},
                )
            )
        for unit in new.ams:
            for tray in unit.trays:
                old_remain = self._tray_remain(old, unit.id, tray.id)
                if (
                    tray.remain is not None
                    and 0 < tray.remain < FILAMENT_LOW_REMAIN
                    and (old_remain is None or old_remain >= FILAMENT_LOW_REMAIN)
                ):
                    events.append(
                        ("filament_low", {"ams_id": unit.id, "tray_id": tray.id, "remaining": tray.remain})
                    )
        for tray in new.vt_tray:
            old_remain = self._tray_remain(old, None, tray.id)
            if (
                tray.remain is not None
                and 0 < tray.remain < FILAMENT_LOW_REMAIN
                and (old_remain is None or old_remain >= FILAMENT_LOW_REMAIN)
            ):
                events.append(("filament_low", {"ams_id": None, "tray_id": tray.id, "remaining": tray.remain}))
        return events

    @callback
    def async_dispatch_status_events(
        self, printer_id: int, old: PrinterStatus, new: PrinterStatus
    ) -> None:
        """Fire transition-derived events (printer error, filament low)."""
        for event_type, data in self._detect_status_events(old, new):
            async_dispatcher_send(
                self.hass,
                self.event_signal,
                {"printer_id": printer_id, "event_type": event_type, "data": data},
            )

    @callback
    def async_dispatch_event(self, printer_id: int, event_type: str, data: dict) -> None:
        """Fire a single event (e.g. a WebSocket print event)."""
        async_dispatcher_send(
            self.hass, self.event_signal, {"printer_id": printer_id, "event_type": event_type, "data": data}
        )

    async def _async_fetch_energy_today(self) -> dict | None:
        """Today's smart-plug energy (kWh + cost) from the archives energy history."""
        from datetime import date as _date

        try:
            points = await self.client.async_get_energy_history(
                bucket="day", date_from=_date.today().isoformat(), tz=str(self.hass.config.time_zone)
            )
        except PrintOpsError as err:
            _LOGGER.debug("Skipping energy history: %s", err)
            return None
        if not points:
            return None
        latest = points[-1]
        return {"kwh": latest.get("energy_kwh", 0.0), "cost": latest.get("energy_cost", 0.0)}

    async def _async_fetch_camera_statuses(self, printers: dict[int, Any]) -> dict[int, dict]:
        statuses: dict[int, dict] = {}
        for printer_id in printers:
            try:
                statuses[printer_id] = await self.client.async_get_camera_status(printer_id)
            except PrintOpsError as err:
                _LOGGER.debug("Skipping camera status for printer %s: %s", printer_id, err)
        return statuses

    async def _async_fetch_quietly(self, what: str, fetch, default: Any):
        """Fetch a slowly-changing resource; failures degrade to the default.

        List results are copied so the coordinator owns its data; dict
        results pass through unchanged. Auth failures log distinctly so a
        key without the needed scope is diagnosable.
        """
        try:
            result = await fetch()
        except PrintOpsAuthError as err:
            _LOGGER.debug("Skipping %s: API key rejected (%s)", what, err)
        except PrintOpsError as err:
            _LOGGER.debug("Skipping %s: %s", what, err)
        else:
            return list(result) if isinstance(result, (list, tuple)) else result
        return default
