"""Buttons for PrintOps printers."""

from __future__ import annotations

import logging
from collections.abc import Awaitable

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import PrintOpsConfigEntry
from .api import PrintOpsAuthError, PrintOpsError
from .coordinator import PrintOpsDataUpdateCoordinator
from .entity import PrintOpsPrinterEntity

_LOGGER = logging.getLogger(__name__)


class PrintOpsActionButton(PrintOpsPrinterEntity, ButtonEntity):
    """A button that triggers a printer action via the PrintOps API."""

    def __init__(
        self,
        coordinator: PrintOpsDataUpdateCoordinator,
        printer_id: int,
        translation_key: str,
        action: Awaitable,
    ) -> None:
        super().__init__(coordinator, printer_id)
        self._attr_translation_key = translation_key
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{printer_id}_{translation_key}"
        self._action = action

    async def async_press(self) -> None:
        try:
            await self._action(self._printer_id)
        except PrintOpsAuthError as err:
            raise HomeAssistantError(f"PrintOps rejected the API key: {err}") from err
        except PrintOpsError as err:
            raise HomeAssistantError(str(err)) from err
        await self.coordinator.async_request_refresh()


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PrintOpsConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up action buttons per printer."""
    coordinator = entry.runtime_data
    client = coordinator.client
    known: set[int] = set()

    BUTTONS = (
        ("pause_print_button", lambda pid: client.async_pause_print(pid)),
        ("resume_print_button", lambda pid: client.async_resume_print(pid)),
        ("stop_print_button", lambda pid: client.async_stop_print(pid)),
        ("clear_plate", lambda pid: client.async_clear_plate(pid)),
        ("clear_hms_errors", lambda pid: client.async_clear_hms_errors(pid)),
        ("refresh_status", lambda pid: client.async_refresh_status(pid)),
        ("connect_printer", lambda pid: client.async_connect_printer(pid)),
        ("disconnect_printer", lambda pid: client.async_disconnect_printer(pid)),
    )

    @callback
    def _async_add() -> None:
        new = [
            PrintOpsActionButton(coordinator, printer_id, translation_key, action)
            for printer_id in coordinator.data.printers
            if printer_id not in known
            for translation_key, action in BUTTONS
        ]
        known.update(coordinator.data.printers)
        if new:
            async_add_entities(new)

    _async_add()
    entry.async_on_unload(coordinator.async_add_listener(_async_add))
