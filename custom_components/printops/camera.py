"""Live camera stream of each printer (MJPEG proxy + snapshots)."""

from __future__ import annotations

import asyncio
import contextlib
import logging

from aiohttp import ClientError, web
from homeassistant.components.camera import Camera
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import PrintOpsConfigEntry
from .api import PrintOpsError
from .coordinator import PrintOpsDataUpdateCoordinator
from .entity import PrintOpsPrinterEntity, setup_coordinator_entities

_LOGGER = logging.getLogger(__name__)

MJPEG_CONTENT_TYPE = "multipart/x-mixed-replace; boundary=frame"


class PrintOpsCamera(PrintOpsPrinterEntity, Camera):
    """The printer's camera: stills from the snapshot endpoint, live view via MJPEG."""

    _attr_translation_key = "camera"

    def __init__(self, coordinator: PrintOpsDataUpdateCoordinator, printer_id: int) -> None:
        PrintOpsPrinterEntity.__init__(self, coordinator, printer_id)
        Camera.__init__(self)
        self._printer_id = printer_id
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{printer_id}_camera"
        self.content_type = "image/jpeg"

    @property
    def is_on(self) -> bool:
        """Camera availability follows the printer's camera (ipcam)."""
        status = self.status
        return status is not None and bool(status.ipcam)

    async def async_camera_image(self, width: int | None = None, height: int | None = None) -> bytes | None:
        """Return a JPEG still from the PrintOps snapshot endpoint."""
        status = self.status
        if status is None or not status.ipcam:
            return None
        try:
            return await self.coordinator.client.async_get_camera_snapshot(self._printer_id)
        except PrintOpsError as err:
            _LOGGER.debug("Camera snapshot unavailable for printer %s: %s", self._printer_id, err)
            return None

    async def handle_async_mjpeg_stream(self, request: web.Request) -> web.StreamResponse | None:
        """Proxy the PrintOps MJPEG stream to the HA camera proxy endpoint."""
        status = self.status
        if status is None or not status.ipcam:
            return None
        try:
            upstream = await self.coordinator.client.async_stream_camera(self._printer_id)
        except PrintOpsError as err:
            raise HomeAssistantError(f"Cannot open camera stream: {err}") from err

        content_type = upstream.content_type or MJPEG_CONTENT_TYPE
        if not content_type.startswith("multipart/"):
            # Not a stream (e.g. a JSON error body) — do not forward it as one.
            upstream.release()
            raise HomeAssistantError(
                f"PrintOps camera stream returned unexpected content type {content_type}"
            )
        response = web.StreamResponse(status=200, headers={"Content-Type": content_type})
        await response.prepare(request)
        _LOGGER.debug("Proxying camera stream of printer %s", self._printer_id)
        try:
            async for chunk in upstream.content.iter_chunked(4096):
                await response.write(chunk)
        except (ClientError, TimeoutError, asyncio.CancelledError, ConnectionResetError):
            pass
        finally:
            with contextlib.suppress(Exception):
                await response.write_eof()
            upstream.release()
        return response


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PrintOpsConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up one camera entity per printer."""
    coordinator = entry.runtime_data

    def build(known: set) -> list[PrintOpsCamera]:
        new = [
            PrintOpsCamera(coordinator, printer_id)
            for printer_id in coordinator.data.printers
            if printer_id not in known
        ]
        known.update(coordinator.data.printers)
        return new

    setup_coordinator_entities(entry, async_add_entities, build)
