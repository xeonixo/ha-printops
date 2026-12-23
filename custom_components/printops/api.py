"""Async REST client for the PrintOps API."""

from __future__ import annotations

import logging
from typing import Any

import aiohttp

from .models import Printer, PrinterStatus, PrintOpsData, QueueItem, SmartPlug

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
        self._base = base_url.rstrip("/") + API_PREFIX
        self._headers = {"X-API-Key": api_key, "Accept": "application/json"}
        self._timeout = aiohttp.ClientTimeout(total=timeout)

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

    async def _get(self, path: str) -> Any:
        return await self._request("GET", path)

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

    async def async_health(self) -> dict[str, Any]:
        """Ping endpoint used by the config flow to validate URL + key."""
        return await self._get("/system/health")

    async def async_get_printers(self) -> list[Printer]:
        data = await self._get("/printers/")
        return [Printer.from_api(item) for item in data]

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
        return PrintOpsData(
            printers={p.id: p for p in printers},
            statuses=statuses,
            queue=list(queue),
            plugs=list(plugs),
        )
