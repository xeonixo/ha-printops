"""Async REST client for the PrintOps API."""

from __future__ import annotations

import logging
from typing import Any

import aiohttp

from .models import (
    FirmwareUpdate,
    MaintenanceOverview,
    PlugStatus,
    Printer,
    PrinterStatus,
    PrintOpsData,
    QueueItem,
    SmartPlug,
)

_LOGGER = logging.getLogger(__name__)

API_PREFIX = "/api/v1"
DEFAULT_TIMEOUT = 10


class PrintOpsError(Exception):
    """Base error for PrintOps API failures."""


class PrintOpsAuthError(PrintOpsError):
    """Invalid or insufficient API key (401/403)."""


class PrintOpsConnectionError(PrintOpsError):
    """PrintOps instance unreachable or timed out."""


class PrintOpsClient:
    """Minimal client for the read endpoints ha-printops needs."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        base_url: str,
        api_key: str,
        timeout: int = DEFAULT_TIMEOUT,
    ) -> None:
        self._session = session
        self._base_url = base_url.rstrip("/")
        self._base = self._base_url + API_PREFIX
        self._headers = {"X-API-Key": api_key, "Accept": "application/json"}
        self._timeout = aiohttp.ClientTimeout(total=timeout)

    @property
    def websocket_url(self) -> str:
        """URL of the live-update WebSocket (/api/v1/ws)."""
        scheme = "ws" if self._base_url.startswith("http://") else "wss"
        _, _, rest = self._base_url.partition("://")
        return f"{scheme}://{rest}{API_PREFIX}/ws"

    async def _request(self, method: str, path: str, params: dict | None = None) -> Any:
        url = f"{self._base}{path}"
        try:
            async with self._session.request(
                method, url, headers=self._headers, params=params, timeout=self._timeout
            ) as resp:
                if resp.status in (401, 403):
                    raise PrintOpsAuthError(f"API key rejected ({resp.status})")
                resp.raise_for_status()
                return await resp.json()
        except PrintOpsAuthError:
            raise
        except (TimeoutError, aiohttp.ClientError) as err:
            raise PrintOpsConnectionError(f"Cannot reach PrintOps: {err}") from err

    async def _get(self, path: str, params: dict | None = None) -> Any:
        return await self._request("GET", path, params=params)

    async def _get_bytes(self, path: str) -> bytes | None:
        """GET a binary resource (404 maps to None)."""
        url = f"{self._base}{path}"
        try:
            async with self._session.request(
                "GET", url, headers=self._headers, timeout=self._timeout
            ) as resp:
                if resp.status in (401, 403):
                    raise PrintOpsAuthError(f"API key rejected ({resp.status})")
                if resp.status == 404:
                    return None
                resp.raise_for_status()
                return await resp.read()
        except PrintOpsAuthError:
            raise
        except (TimeoutError, aiohttp.ClientError) as err:
            raise PrintOpsConnectionError(f"Cannot reach PrintOps: {err}") from err

    async def async_get_printer_cover(self, printer_id: int) -> bytes | None:
        """Cover image of the current print (GET /printers/{id}/cover)."""
        return await self._get_bytes(f"/printers/{printer_id}/cover")

    async def _post(self, path: str, params: dict | None = None) -> Any:
        return await self._request("POST", path, params=params)

    async def _post_json(self, path: str, payload: dict) -> Any:
        """POST a JSON body (the client sends headers for the JSON content type)."""
        url = f"{self._base}{path}"
        headers = {**self._headers, "Content-Type": "application/json"}
        try:
            async with self._session.request("POST", url, headers=headers, json=payload, timeout=self._timeout) as resp:
                if resp.status in (401, 403):
                    raise PrintOpsAuthError(f"API key rejected ({resp.status})")
                resp.raise_for_status()
                return await resp.json()
        except PrintOpsAuthError:
            raise
        except (TimeoutError, aiohttp.ClientError) as err:
            raise PrintOpsConnectionError(f"Cannot reach PrintOps: {err}") from err

    async def async_get_ws_token(self) -> str:
        """Mint a WebSocket token (POST /auth/ws-token).

        Requires the websocket connect permission; read-only keys work on
        PrintOps instances that grant it.
        """
        data = await self._post("/auth/ws-token")
        token = data.get("token") if isinstance(data, dict) else None
        if not token:
            raise PrintOpsError("PrintOps returned no WebSocket token")
        return token

    async def async_health(self) -> dict[str, Any]:
        """Ping endpoint used by the config flow to validate URL + key."""
        return await self._get("/system/health")

    async def async_get_printers(self) -> list[Printer]:
        data = await self._get("/printers/")
        # Contain malformed records so one bad entry cannot fail the whole
        # coordinator refresh (statuses are already contained per printer).
        printers: list[Printer] = []
        for item in data:
            try:
                printers.append(Printer.from_api(item))
            except (KeyError, TypeError, AttributeError) as err:
                _LOGGER.debug("Skipping malformed printer record: %s", err)
        return printers

    async def async_get_printer_status(self, printer_id: int) -> PrinterStatus:
        data = await self._get(f"/printers/{printer_id}/status")
        return PrinterStatus.from_api(data)

    async def async_get_queue(self) -> list[QueueItem]:
        data = await self._get("/queue/")
        return [QueueItem.from_api(item) for item in data]

    async def async_get_smart_plugs(self) -> list[SmartPlug]:
        data = await self._get("/smart-plugs/")
        return [SmartPlug.from_api(item) for item in data]

    # --- Control endpoints (require API key scope can_control_printer / can_queue) ---

    async def async_pause_print(self, printer_id: int) -> None:
        await self._post(f"/printers/{printer_id}/print/pause")

    async def async_resume_print(self, printer_id: int) -> None:
        await self._post(f"/printers/{printer_id}/print/resume")

    async def async_stop_print(self, printer_id: int) -> None:
        await self._post(f"/printers/{printer_id}/print/stop")

    async def async_set_chamber_light(self, printer_id: int, on: bool) -> None:
        await self._post(f"/printers/{printer_id}/chamber-light", params={"on": "true" if on else "false"})

    async def async_set_print_speed(self, printer_id: int, mode: int) -> None:
        await self._post(f"/printers/{printer_id}/print-speed", params={"mode": str(mode)})

    async def async_start_queue_item(self, item_id: int, skip_filament_check: bool = False) -> None:
        await self._post(
            f"/queue/{item_id}/start",
            params={"skip_filament_check": "true" if skip_filament_check else "false"},
        )

    async def async_cancel_queue_item(self, item_id: int) -> None:
        await self._post(f"/queue/{item_id}/cancel")

    async def async_clear_plate(self, printer_id: int) -> None:
        """Acknowledge a cleared build plate so the next queued print starts."""
        await self._post(f"/printers/{printer_id}/clear-plate")

    async def async_start_drying(
        self, printer_id: int, ams_id: int, temp: int, duration: int, filament: str = "", rotate_tray: bool = False
    ) -> None:
        """Start an AMS drying cycle (temp 45-85 °C, duration 1-24 h)."""
        await self._post(
            f"/printers/{printer_id}/drying/start",
            params={
                "ams_id": str(ams_id),
                "temp": str(temp),
                "duration": str(duration),
                "filament": filament,
                "rotate_tray": "true" if rotate_tray else "false",
            },
        )

    async def async_stop_drying(self, printer_id: int, ams_id: int) -> None:
        await self._post(f"/printers/{printer_id}/drying/stop", params={"ams_id": str(ams_id)})

    async def async_get_plug_status(self, plug_id: int) -> PlugStatus:
        data = await self._get(f"/smart-plugs/{plug_id}/status")
        return PlugStatus.from_api(plug_id, data)

    async def async_control_plug(self, plug_id: int, action: str) -> None:
        """Switch a smart plug on/off (POST /smart-plugs/{id}/control)."""
        if action not in ("on", "off", "toggle"):
            raise ValueError(f"Invalid plug action: {action}")
        await self._post_json(f"/smart-plugs/{plug_id}/control", {"action": action})

    async def async_get_maintenance_overview(self) -> list[MaintenanceOverview]:
        data = await self._get("/maintenance/overview")
        return [MaintenanceOverview.from_api(item) for item in data]

    async def async_get_firmware_updates(self) -> list[FirmwareUpdate]:
        data = await self._get("/firmware/updates")
        return [FirmwareUpdate.from_api(item) for item in data.get("updates") or []]

    # --- Printer hardware control (scope can_control_printer) ---

    async def async_set_nozzle_temperature(self, printer_id: int, target: int, nozzle: int = 0) -> None:
        await self._post(
            f"/printers/{printer_id}/temperature/nozzle",
            params={"target": str(target), "nozzle": str(nozzle)},
        )

    async def async_set_bed_temperature(self, printer_id: int, target: int) -> None:
        await self._post(f"/printers/{printer_id}/temperature/bed", params={"target": str(target)})

    async def async_set_chamber_temperature(self, printer_id: int, target: int) -> None:
        await self._post(f"/printers/{printer_id}/temperature/chamber", params={"target": str(target)})

    async def async_set_fan_speed(self, printer_id: int, fan: str, speed: int) -> None:
        if fan not in ("part", "aux", "aux2", "chamber"):
            raise ValueError(f"Invalid fan: {fan}")
        await self._post(f"/printers/{printer_id}/fan-speed", params={"fan": fan, "speed": str(speed)})

    async def async_select_extruder(self, printer_id: int, extruder: int) -> None:
        await self._post(f"/printers/{printer_id}/select-extruder", params={"extruder": str(extruder)})

    async def async_set_airduct_mode(self, printer_id: int, mode: str) -> None:
        await self._post(f"/printers/{printer_id}/airduct-mode", params={"mode": mode})

    async def async_clear_hms_errors(self, printer_id: int) -> None:
        await self._post(f"/printers/{printer_id}/hms/clear")

    async def async_skip_objects(self, printer_id: int, object_ids: list[int]) -> None:
        await self._post(
            f"/printers/{printer_id}/print/skip-objects",
            params=[("object_ids", str(object_id)) for object_id in object_ids],
        )

    async def async_ams_load(self, printer_id: int, tray_id: int) -> None:
        await self._post(f"/printers/{printer_id}/ams/load", params={"tray_id": str(tray_id)})

    async def async_ams_unload(self, printer_id: int, tray_id: int | None = None) -> None:
        params = {"tray_id": str(tray_id)} if tray_id is not None else None
        await self._post(f"/printers/{printer_id}/ams/unload", params=params)

    async def async_ams_unload_all(self, printer_id: int, ams_id: int) -> None:
        await self._post(f"/printers/{printer_id}/ams/unload-all", params={"ams_id": str(ams_id)})

    async def async_set_ams_backup(self, printer_id: int, enabled: bool) -> None:
        await self._post(
            f"/printers/{printer_id}/ams-backup",
            params={"enabled": "true" if enabled else "false"},
        )

    async def async_refresh_status(self, printer_id: int) -> None:
        await self._post(f"/printers/{printer_id}/refresh-status")

    async def async_connect_printer(self, printer_id: int) -> None:
        await self._post(f"/printers/{printer_id}/connect")

    async def async_disconnect_printer(self, printer_id: int) -> None:
        await self._post(f"/printers/{printer_id}/disconnect")

    async def async_get_camera_snapshot(self, printer_id: int) -> bytes | None:
        return await self._get_bytes(f"/printers/{printer_id}/camera/snapshot")

    async def async_get_camera_status(self, printer_id: int) -> dict:
        return await self._get(f"/printers/{printer_id}/camera/status")

    async def async_stream_camera(self, printer_id: int, fps: int = 10) -> aiohttp.ClientResponse:
        """Open the camera MJPEG stream (GET /printers/{id}/camera/stream).

        Returns the raw response for proxying — the multipart stream has no
        end, so the caller owns closing the connection.
        """
        url = f"{self._base}/printers/{printer_id}/camera/stream"
        timeout = aiohttp.ClientTimeout(total=None, sock_connect=DEFAULT_TIMEOUT, sock_read=90)
        try:
            resp = await self._session.get(
                url, params={"fps": fps}, headers=self._headers, timeout=timeout
            )
        except (TimeoutError, aiohttp.ClientError) as err:
            raise PrintOpsConnectionError(f"Cannot reach PrintOps: {err}") from err
        if resp.status in (401, 403):
            resp.release()
            raise PrintOpsAuthError(f"API key rejected ({resp.status})")
        if resp.status != 200:
            resp.release()
            raise PrintOpsError(f"Camera stream unavailable (HTTP {resp.status})")
        return resp

    # --- Archives / statistics (scope stats:read / archives:read) ---

    async def async_get_archive_stats(self) -> dict:
        return await self._get("/archives/stats")

    async def async_get_last_prints(self) -> list[dict]:
        """The most recent completed print per printer (GET /archives/last-per-printer)."""
        return await self._get("/archives/last-per-printer")

    async def async_get_energy_history(
        self, bucket: str = "day", date_from: str | None = None, tz: str | None = None
    ) -> list[dict]:
        params: dict[str, str] = {"bucket": bucket}
        if date_from is not None:
            params["date_from"] = date_from
        if tz is not None:
            params["tz"] = tz
        return await self._get("/archives/energy-history", params=params)


    async def async_fetch_all(self) -> PrintOpsData:
        """Fetch printers, all printer statuses, queue and plugs in parallel."""
        import asyncio as _asyncio

        printers = await self.async_get_printers()
        statuses_raw, queue, plugs = await _asyncio.gather(
            _asyncio.gather(
                *(self.async_get_printer_status(p.id) for p in printers),
                return_exceptions=True,
            ),
            self.async_get_queue(),
            self.async_get_smart_plugs(),
        )
        statuses: dict[int, PrinterStatus] = {}
        for result in statuses_raw:
            if isinstance(result, PrinterStatus):
                statuses[result.printer_id] = result
            elif isinstance(result, Exception):
                _LOGGER.debug("Status fetch failed for one printer: %s", result)

        plug_statuses_raw = await _asyncio.gather(
            *(self.async_get_plug_status(plug.id) for plug in plugs),
            return_exceptions=True,
        )
        plug_statuses: dict[int, PlugStatus] = {}
        for plug, result in zip(plugs, plug_statuses_raw, strict=False):
            if isinstance(result, PlugStatus):
                plug_statuses[plug.id] = result
            elif isinstance(result, Exception):
                _LOGGER.debug("Plug status fetch failed for plug %s: %s", plug.id, result)

        return PrintOpsData(
            printers={p.id: p for p in printers},
            statuses=statuses,
            queue=list(queue),
            plugs=list(plugs),
            plug_statuses=plug_statuses,
        )
