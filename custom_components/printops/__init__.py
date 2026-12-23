"""The PrintOps integration."""

from __future__ import annotations

import inspect
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_DEVICE_ID, ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from . import ws as printops_ws
from .api import PrintOpsAuthError, PrintOpsClient, PrintOpsError
from .const import (
    ATTR_DURATION,
    ATTR_ITEM_ID,
    ATTR_MODE,
    ATTR_OBJECT_IDS,
    ATTR_ON,
    ATTR_ROTATE_TRAY,
    ATTR_SKIP_FILAMENT_CHECK,
    ATTR_TEMP,
    ATTR_TRAY_ID,
    CONF_API_KEY,
    CONF_URL,
    DOMAIN,
    DRYING_MAX_DURATION,
    DRYING_MAX_TEMP,
    DRYING_MIN_DURATION,
    DRYING_MIN_TEMP,
    PLATFORMS,
    SERVICE_AMS_LOAD,
    SERVICE_AMS_UNLOAD,
    SERVICE_AMS_UNLOAD_ALL,
    SERVICE_CANCEL_QUEUE_ITEM,
    SERVICE_PAUSE_PRINT,
    SERVICE_RESUME_PRINT,
    SERVICE_SET_CHAMBER_LIGHT,
    SERVICE_SET_PRINT_SPEED,
    SERVICE_SKIP_OBJECTS,
    SERVICE_START_DRYING,
    SERVICE_START_QUEUE_ITEM,
    SERVICE_STOP_DRYING,
    SERVICE_STOP_PRINT,
)
from .coordinator import PrintOpsDataUpdateCoordinator

type PrintOpsConfigEntry = ConfigEntry[PrintOpsDataUpdateCoordinator]


async def async_migrate_entry(hass: HomeAssistant, entry: PrintOpsConfigEntry) -> bool:
    """Migrate config entry to the current version."""
    if entry.version > 2:
        return False
    if entry.version == 1:
        # Version 2 scopes all unique ids and plug device identifiers to the
        # config entry, so a second PrintOps instance does not collide.
        entry_id = entry.entry_id
        # Newer Home Assistant renamed the async_update_entity keyword from
        # new_unique_id to unique_id; use whichever this HA version accepts.
        unique_id_kwarg = next(
            key
            for key in ("unique_id", "new_unique_id")
            if key in inspect.signature(er.EntityRegistry.async_update_entity).parameters
        )

        def _migrate_entity(old_entry: er.RegistryEntry) -> dict[str, Any] | None:
            if old_entry.unique_id.startswith(f"{entry_id}_"):
                return None
            return {unique_id_kwarg: f"{entry_id}_{old_entry.unique_id}"}

        await er.async_migrate_entries(hass, entry_id, _migrate_entity)

        dev_reg = dr.async_get(hass)
        for device in dr.async_entries_for_config_entry(dev_reg, entry_id):
            for domain, ident in device.identifiers:
                if domain == DOMAIN and ident.startswith("plug_"):
                    dev_reg.async_update_device(
                        device.id,
                        new_identifiers={(DOMAIN, f"{entry_id}_{ident}")},
                    )
                    break

        hass.config_entries.async_update_entry(entry, version=2)
    return True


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

    hub_device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.entry_id)},
        name="PrintOps",
        manufacturer="PrintOps",
    )
    coordinator.hub_device_id = hub_device.id

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    websocket = printops_ws.PrintOpsWebSocket(hass, coordinator)
    websocket.async_start()
    entry.async_on_unload(websocket.async_stop)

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
                SERVICE_START_DRYING,
                SERVICE_STOP_DRYING,
                SERVICE_AMS_LOAD,
                SERVICE_AMS_UNLOAD,
                SERVICE_AMS_UNLOAD_ALL,
                SERVICE_SKIP_OBJECTS,
            ):
                hass.services.async_remove(DOMAIN, service)
    return unload_ok


async def _async_update_listener(hass: HomeAssistant, entry: PrintOpsConfigEntry) -> None:
    """Reload when options (scan interval) change."""
    await hass.config_entries.async_reload(entry.entry_id)


def _resolve_queue_coordinator(hass: HomeAssistant, call: ServiceCall) -> PrintOpsDataUpdateCoordinator:
    """Resolve the PrintOps instance for a queue item service call.

    An optional device/entity target selects the instance; without one the
    first configured instance is used (previous behavior).
    """
    coordinators = hass.data.get(DOMAIN, {})
    if not coordinators:
        raise ServiceValidationError("No PrintOps instance configured")

    entry_id: str | None = None
    dev_reg = dr.async_get(hass)
    ent_reg = er.async_get(hass)
    device_id = call.data.get(ATTR_DEVICE_ID)
    entity_id = call.data.get(ATTR_ENTITY_ID)
    if device_id:
        device = dev_reg.async_get(device_id)
        if device is not None:
            entry_id = next(iter(device.config_entries), None)
    elif entity_id:
        reg_entry = ent_reg.async_get(entity_id)
        if reg_entry is not None and reg_entry.device_id:
            device = dev_reg.async_get(reg_entry.device_id)
            if device is not None:
                entry_id = next(iter(device.config_entries), None)
    if entry_id is not None and entry_id in coordinators:
        return coordinators[entry_id]
    if device_id or entity_id:
        raise ServiceValidationError("Target does not belong to a configured PrintOps instance")
    return next(iter(coordinators.values()))


def _resolve_ams_unit(hass: HomeAssistant, call: ServiceCall) -> tuple[PrintOpsDataUpdateCoordinator, int, int]:
    """Resolve an AMS-device service target to (coordinator, printer_id, unit_id)."""
    dev_reg = dr.async_get(hass)
    device = dev_reg.async_get(call.data[ATTR_DEVICE_ID])
    if device is None:
        raise ServiceValidationError("Target is not a PrintOps AMS unit")

    for domain, ident in device.identifiers:
        if domain != DOMAIN or "_ams_" not in ident:
            continue
        # AMS devices are identified as "{serial}_ams_{unit_id}".
        serial, _, unit_id = ident.rpartition("_ams_")
        if not serial or not unit_id.isdigit():
            break
        for coordinator in hass.data.get(DOMAIN, {}).values():
            for printer_id, printer in coordinator.data.printers.items():
                if printer.serial_number == serial:
                    return coordinator, printer_id, int(unit_id)
        raise ServiceValidationError(f"No PrintOps printer found for AMS unit of serial {serial}")

    raise ServiceValidationError("Target is not a PrintOps AMS unit")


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
        coordinator = _resolve_queue_coordinator(hass, call)
        try:
            await coordinator.client.async_start_queue_item(item_id, skip)
        except PrintOpsError as err:
            raise HomeAssistantError(str(err)) from err
        await coordinator.async_request_refresh()

    async def _handle_cancel_item(call: ServiceCall) -> None:
        item_id = int(call.data[ATTR_ITEM_ID])
        coordinator = _resolve_queue_coordinator(hass, call)
        try:
            await coordinator.client.async_cancel_queue_item(item_id)
        except PrintOpsError as err:
            raise HomeAssistantError(str(err)) from err
        await coordinator.async_request_refresh()

    async def _handle_start_drying(call: ServiceCall) -> None:
        coordinator, printer_id, unit_id = _resolve_ams_unit(hass, call)
        temp = int(call.data.get(ATTR_TEMP, DRYING_MIN_TEMP))
        duration = int(call.data.get(ATTR_DURATION, 4))
        if not DRYING_MIN_TEMP <= temp <= DRYING_MAX_TEMP:
            raise ServiceValidationError(f"Temperature must be {DRYING_MIN_TEMP}-{DRYING_MAX_TEMP} °C")
        if not DRYING_MIN_DURATION <= duration <= DRYING_MAX_DURATION:
            raise ServiceValidationError(f"Duration must be {DRYING_MIN_DURATION}-{DRYING_MAX_DURATION} hours")
        try:
            await coordinator.client.async_start_drying(
                printer_id,
                unit_id,
                temp,
                duration,
                rotate_tray=bool(call.data.get(ATTR_ROTATE_TRAY, False)),
            )
        except PrintOpsAuthError as err:
            raise HomeAssistantError(f"PrintOps rejected the API key: {err}") from err
        except PrintOpsError as err:
            raise HomeAssistantError(str(err)) from err
        await coordinator.async_request_refresh()

    async def _handle_stop_drying(call: ServiceCall) -> None:
        coordinator, printer_id, unit_id = _resolve_ams_unit(hass, call)
        try:
            await coordinator.client.async_stop_drying(printer_id, unit_id)
        except PrintOpsAuthError as err:
            raise HomeAssistantError(f"PrintOps rejected the API key: {err}") from err
        except PrintOpsError as err:
            raise HomeAssistantError(str(err)) from err
        await coordinator.async_request_refresh()


    async def _handle_ams_load(call: ServiceCall) -> None:
        """Load filament from a global tray id (ams_id*4+slot, 254/255 external)."""
        coordinator, printer_id = _resolve_printer(hass, call)
        try:
            await coordinator.client.async_ams_load(printer_id, int(call.data[ATTR_TRAY_ID]))
        except PrintOpsAuthError as err:
            raise HomeAssistantError(f"PrintOps rejected the API key: {err}") from err
        except PrintOpsError as err:
            raise HomeAssistantError(str(err)) from err
        await coordinator.async_request_refresh()

    async def _handle_ams_unload(call: ServiceCall) -> None:
        coordinator, printer_id = _resolve_printer(hass, call)
        tray_id = call.data.get(ATTR_TRAY_ID)
        try:
            await coordinator.client.async_ams_unload(
                printer_id, int(tray_id) if tray_id is not None else None
            )
        except PrintOpsAuthError as err:
            raise HomeAssistantError(f"PrintOps rejected the API key: {err}") from err
        except PrintOpsError as err:
            raise HomeAssistantError(str(err)) from err
        await coordinator.async_request_refresh()

    async def _handle_ams_unload_all(call: ServiceCall) -> None:
        coordinator, printer_id, unit_id = _resolve_ams_unit(hass, call)
        try:
            await coordinator.client.async_ams_unload_all(printer_id, unit_id)
        except PrintOpsAuthError as err:
            raise HomeAssistantError(f"PrintOps rejected the API key: {err}") from err
        except PrintOpsError as err:
            raise HomeAssistantError(str(err)) from err
        await coordinator.async_request_refresh()

    async def _handle_skip_objects(call: ServiceCall) -> None:
        coordinator, printer_id = _resolve_printer(hass, call)
        object_ids = [int(object_id) for object_id in call.data[ATTR_OBJECT_IDS]]
        if not object_ids:
            raise ServiceValidationError("At least one object ID is required")
        try:
            await coordinator.client.async_skip_objects(printer_id, object_ids)
        except PrintOpsAuthError as err:
            raise HomeAssistantError(f"PrintOps rejected the API key: {err}") from err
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
                vol.Optional(ATTR_DEVICE_ID): str,
                vol.Optional(ATTR_ENTITY_ID): str,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_CANCEL_QUEUE_ITEM,
        _handle_cancel_item,
        schema=vol.Schema(
            {
                vol.Required(ATTR_ITEM_ID): vol.Coerce(int),
                vol.Optional(ATTR_DEVICE_ID): str,
                vol.Optional(ATTR_ENTITY_ID): str,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_START_DRYING,
        _handle_start_drying,
        schema=vol.Schema(
            {
                vol.Required(ATTR_DEVICE_ID): str,
                vol.Optional(ATTR_TEMP, default=DRYING_MIN_TEMP): vol.All(vol.Coerce(int)),
                vol.Optional(ATTR_DURATION, default=4): vol.All(vol.Coerce(int)),
                vol.Optional(ATTR_ROTATE_TRAY, default=False): bool,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_STOP_DRYING,
        _handle_stop_drying,
        schema=vol.Schema({vol.Required(ATTR_DEVICE_ID): str}),
    )
    _printer_target = vol.Schema(
        {
            vol.Required(ATTR_DEVICE_ID): str,
            vol.Optional(ATTR_ENTITY_ID): str,
        }
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_AMS_LOAD,
        _handle_ams_load,
        schema=_printer_target.extend({vol.Required(ATTR_TRAY_ID): vol.Coerce(int)}),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_AMS_UNLOAD,
        _handle_ams_unload,
        schema=_printer_target.extend({vol.Optional(ATTR_TRAY_ID): vol.Coerce(int)}),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_AMS_UNLOAD_ALL,
        _handle_ams_unload_all,
        schema=vol.Schema({vol.Required(ATTR_DEVICE_ID): str}),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SKIP_OBJECTS,
        _handle_skip_objects,
        schema=_printer_target.extend({vol.Required(ATTR_OBJECT_IDS): [vol.Coerce(int)]}),
    )
