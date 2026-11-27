"""The PrintOps integration."""

from __future__ import annotations

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_DEVICE_ID, ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import PrintOpsAuthError, PrintOpsClient, PrintOpsError
from .const import (
    ATTR_ITEM_ID,
    ATTR_MODE,
    ATTR_ON,
    ATTR_SKIP_FILAMENT_CHECK,
    CONF_API_KEY,
    CONF_URL,
    DOMAIN,
    PLATFORMS,
    SERVICE_CANCEL_QUEUE_ITEM,
    SERVICE_PAUSE_PRINT,
    SERVICE_RESUME_PRINT,
    SERVICE_SET_CHAMBER_LIGHT,
    SERVICE_SET_PRINT_SPEED,
    SERVICE_START_QUEUE_ITEM,
    SERVICE_STOP_PRINT,
)
from .coordinator import PrintOpsDataUpdateCoordinator

type PrintOpsConfigEntry = ConfigEntry[PrintOpsDataUpdateCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: PrintOpsConfigEntry) -> bool:
    """Set up PrintOps from a config entry."""
    client = PrintOpsClient(
        async_get_clientsession(hass),
        entry.data[CONF_URL],
        entry.data[CONF_API_KEY],
    )
    coordinator = PrintOpsDataUpdateCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    await _async_register_services(hass)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: PrintOpsConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)
        if not hass.data[DOMAIN]:
            for service in (
                SERVICE_PAUSE_PRINT,
                SERVICE_RESUME_PRINT,
                SERVICE_STOP_PRINT,
                SERVICE_SET_CHAMBER_LIGHT,
                SERVICE_SET_PRINT_SPEED,
                SERVICE_START_QUEUE_ITEM,
                SERVICE_CANCEL_QUEUE_ITEM,
            ):
                hass.services.async_remove(DOMAIN, service)
    return unload_ok


async def _async_update_listener(hass: HomeAssistant, entry: PrintOpsConfigEntry) -> None:
    """Reload when options (scan interval) change."""
    await hass.config_entries.async_reload(entry.entry_id)


def _resolve_printer(hass: HomeAssistant, call: ServiceCall) -> tuple[PrintOpsDataUpdateCoordinator, int]:
    """Resolve a device/entity target to (coordinator, printer_id)."""
    dev_reg = dr.async_get(hass)
    ent_reg = er.async_get(hass)

    device_id = call.data.get(ATTR_DEVICE_ID)
    entity_id = call.data.get(ATTR_ENTITY_ID)
    serial: str | None = None
    if device_id:
        device = dev_reg.async_get(device_id)
        if device:
            for domain, ident in device.identifiers:
                if domain == DOMAIN and not ident.startswith("plug_"):
                    serial = ident
    if serial is None and entity_id:
        entry = ent_reg.async_get(entity_id)
        if entry and entry.device_id:
            device = dev_reg.async_get(entry.device_id)
            if device:
                for domain, ident in device.identifiers:
                    if domain == DOMAIN and not ident.startswith("plug_"):
                        serial = ident
    if serial is None:
        raise ServiceValidationError("Target is not a PrintOps printer")

    for coordinator in hass.data.get(DOMAIN, {}).values():
        for printer_id, printer in coordinator.data.printers.items():
            if printer.serial_number == serial:
                return coordinator, printer_id
    raise ServiceValidationError(f"Printer {serial} is not known to any configured PrintOps instance")


async def _async_register_services(hass: HomeAssistant) -> None:
    """Register domain services (idempotent across multiple entries)."""

    async def _with_printer(call: ServiceCall, action) -> None:
        coordinator, printer_id = _resolve_printer(hass, call)
        try:
            await action(coordinator.client, printer_id)
        except PrintOpsAuthError as err:
            raise HomeAssistantError(f"PrintOps rejected the API key: {err}") from err
        except PrintOpsError as err:
            raise HomeAssistantError(str(err)) from err
        await coordinator.async_request_refresh()

    async def _handle_pause(call: ServiceCall) -> None:
        await _with_printer(call, lambda client, pid: client.async_pause_print(pid))

    async def _handle_resume(call: ServiceCall) -> None:
        await _with_printer(call, lambda client, pid: client.async_resume_print(pid))

    async def _handle_stop(call: ServiceCall) -> None:
        await _with_printer(call, lambda client, pid: client.async_stop_print(pid))

    async def _handle_light(call: ServiceCall) -> None:
        await _with_printer(call, lambda client, pid: client.async_set_chamber_light(pid, bool(call.data[ATTR_ON])))

    async def _handle_speed(call: ServiceCall) -> None:
        mode = int(call.data[ATTR_MODE])
        if mode not in (1, 2, 3, 4):
            raise ServiceValidationError("mode must be 1-4")
        await _with_printer(call, lambda client, pid: client.async_set_print_speed(pid, mode))

    async def _handle_start_item(call: ServiceCall) -> None:
        item_id = int(call.data[ATTR_ITEM_ID])
        skip = bool(call.data.get(ATTR_SKIP_FILAMENT_CHECK, False))
        coordinator = next(iter(hass.data.get(DOMAIN, {}).values()), None)
        if coordinator is None:
            raise ServiceValidationError("No PrintOps instance configured")
        try:
            await coordinator.client.async_start_queue_item(item_id, skip)
        except PrintOpsError as err:
            raise HomeAssistantError(str(err)) from err
        await coordinator.async_request_refresh()

    async def _handle_cancel_item(call: ServiceCall) -> None:
        item_id = int(call.data[ATTR_ITEM_ID])
        coordinator = next(iter(hass.data.get(DOMAIN, {}).values()), None)
        if coordinator is None:
            raise ServiceValidationError("No PrintOps instance configured")
        try:
            await coordinator.client.async_cancel_queue_item(item_id)
        except PrintOpsError as err:
            raise HomeAssistantError(str(err)) from err
        await coordinator.async_request_refresh()

    hass.services.async_register(DOMAIN, SERVICE_PAUSE_PRINT, _handle_pause)
    hass.services.async_register(DOMAIN, SERVICE_RESUME_PRINT, _handle_resume)
    hass.services.async_register(DOMAIN, SERVICE_STOP_PRINT, _handle_stop)
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_CHAMBER_LIGHT,
        _handle_light,
        schema=vol.Schema({vol.Required(ATTR_ON): bool}, extra=vol.ALLOW_EXTRA),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_PRINT_SPEED,
        _handle_speed,
        schema=vol.Schema(
            {vol.Required(ATTR_MODE): vol.All(vol.Coerce(int), vol.In([1, 2, 3, 4]))},
            extra=vol.ALLOW_EXTRA,
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_START_QUEUE_ITEM,
        _handle_start_item,
        schema=vol.Schema(
            {
                vol.Required(ATTR_ITEM_ID): vol.Coerce(int),
                vol.Optional(ATTR_SKIP_FILAMENT_CHECK, default=False): bool,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_CANCEL_QUEUE_ITEM,
        _handle_cancel_item,
        schema=vol.Schema({vol.Required(ATTR_ITEM_ID): vol.Coerce(int)}),
    )
