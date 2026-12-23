"""Data update coordinator for PrintOps."""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import PrintOpsAuthError, PrintOpsClient, PrintOpsConnectionError, PrintOpsError
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN
from .models import PrintOpsData

_LOGGER = logging.getLogger(__name__)

MAINTENANCE_REFRESH_INTERVAL = 10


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
                "maintenance", self.client.async_get_maintenance_overview
            )
            data.firmware = await self._async_fetch_quietly(
                "firmware updates", self.client.async_get_firmware_updates
            )
        else:
            data.maintenance = self.data.maintenance if self.data else []
            data.firmware = self.data.firmware if self.data else []
        return data

    async def _async_fetch_quietly(self, what: str, fetch) -> list:
        """Fetch a slowly-changing resource; failures degrade to empty data."""
        try:
            return list(await fetch())
        except PrintOpsAuthError as err:
            _LOGGER.debug("Skipping %s: API key rejected (%s)", what, err)
        except PrintOpsError as err:
            _LOGGER.debug("Skipping %s: %s", what, err)
        return []
