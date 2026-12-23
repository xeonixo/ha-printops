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


class PrintOpsDataUpdateCoordinator(DataUpdateCoordinator[PrintOpsData]):
    """Poll printers, statuses, queue and plugs from one PrintOps instance."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: PrintOpsClient) -> None:
        self.client = client
        self.hub_device_id: str | None = None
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
            return await self.client.async_fetch_all()
        except PrintOpsAuthError as err:
            raise ConfigEntryAuthFailed(err) from err
        except PrintOpsConnectionError as err:
            raise UpdateFailed(str(err)) from err
        except PrintOpsError as err:
            raise UpdateFailed(str(err)) from err
