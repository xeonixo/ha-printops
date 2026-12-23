"""Live status updates via the PrintOps WebSocket (/api/v1/ws)."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from aiohttp import ClientError, WSMsgType
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import PrintOpsAuthError, PrintOpsError
from .coordinator import PrintOpsDataUpdateCoordinator
from .models import PrinterStatus, PrintOpsData

_LOGGER = logging.getLogger(__name__)

INITIAL_BACKOFF = 5
MAX_BACKOFF = 60


class PrintOpsWebSocket:
    """Push-based printer status updates with polling as fallback.

    The server pushes ``printer_status`` events; each event replaces the
    polled status of that printer and notifies the entities immediately.
    Connection failures back off and the coordinator keeps polling, so a
    WebSocket outage never leaves the integration without data.
    """

    def __init__(self, hass: HomeAssistant, coordinator: PrintOpsDataUpdateCoordinator) -> None:
        self._hass = hass
        self._coordinator = coordinator
        self._client = coordinator.client
        self._task: asyncio.Task | None = None
        self._stopping = False

    def async_start(self) -> None:
        """Start listening in a background task."""
        self._stopping = False
        self._task = self._hass.async_create_background_task(
            self._async_run(),
            "printops_websocket",
        )

    async def async_stop(self) -> None:
        """Stop listening."""
        self._stopping = True
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _async_run(self) -> None:
        backoff = INITIAL_BACKOFF
        session = async_get_clientsession(self._hass)
        while not self._stopping:
            try:
                token = await self._client.async_get_ws_token()
            except PrintOpsAuthError as err:
                _LOGGER.info(
                    "PrintOps rejected the WebSocket token; staying with polling (%s). "
                    "The API key needs the websocket connect permission",
                    err,
                )
                return
            except PrintOpsError as err:
                _LOGGER.debug("WebSocket token unavailable, retrying: %s", err)
                await self._async_backoff_sleep(backoff)
                backoff = min(backoff * 2, MAX_BACKOFF)
                continue

            try:
                async with session.ws_connect(
                    self._client.websocket_url,
                    params={"token": token},
                    heartbeat=20,
                ) as ws:
                    _LOGGER.debug("PrintOps WebSocket connected")
                    backoff = INITIAL_BACKOFF
                    async for msg in ws:
                        if self._stopping:
                            return
                        if msg.type == WSMsgType.TEXT:
                            try:
                                self._handle_message(msg.json())
                            except ValueError:
                                _LOGGER.debug("Ignoring malformed WebSocket message")
                        elif msg.type in (WSMsgType.CLOSE, WSMsgType.CLOSING, WSMsgType.CLOSED, WSMsgType.ERROR):
                            break
            except asyncio.CancelledError:
                raise
            except (TimeoutError, ClientError) as err:
                _LOGGER.debug("PrintOps WebSocket dropped, reconnecting: %s", err)

            if self._stopping:
                return
            await self._async_backoff_sleep(backoff)
            backoff = min(backoff * 2, MAX_BACKOFF)

    async def _async_backoff_sleep(self, backoff: float) -> None:
        """Sleep that reacts to a stop request."""
        try:
            await asyncio.sleep(backoff)
        except asyncio.CancelledError:
            self._stopping = True
            raise

    @callback
    def _handle_message(self, message: dict[str, Any]) -> None:
        """Apply one WebSocket event to the coordinator data."""
        msg_type = message.get("type")
        if msg_type in ("print_start", "print_complete"):
            printer_id = message.get("printer_id")
            if type(printer_id) is int and printer_id in self._coordinator.data.printers:
                data = dict(message.get("data") or {})
                if msg_type == "print_start":
                    self._coordinator.async_dispatch_event(printer_id, "print_started", data)
                else:
                    event = "print_failed" if str(data.get("status", "")).lower() == "failed" else "print_completed"
                    self._coordinator.async_dispatch_event(printer_id, event, data)
            return
        if msg_type != "printer_status":
            return
        printer_id = message.get("printer_id")
        if type(printer_id) is not int:
            return
        data = self._coordinator.data
        if printer_id not in data.printers:
            return
        payload = dict(message.get("data") or {})
        payload.setdefault("id", printer_id)
        new_status = PrinterStatus.from_api(payload)
        old_status = data.statuses.get(printer_id)
        if old_status is not None:
            self._coordinator.async_dispatch_status_events(printer_id, old_status, new_status)
        statuses = dict(data.statuses)
        statuses[printer_id] = new_status
        self._coordinator.async_set_updated_data(
            PrintOpsData(
                printers=data.printers,
                statuses=statuses,
                queue=data.queue,
                plugs=data.plugs,
                plug_statuses=data.plug_statuses,
                maintenance=data.maintenance,
                firmware=data.firmware,
                stats=data.stats,
                energy_today=data.energy_today,
                camera_statuses=data.camera_statuses,
            )
        )
