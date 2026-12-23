"""Tests for issue #3: WebSocket push, queue, plugs, control entities, drying."""

from __future__ import annotations

import asyncio

import pytest
from aiohttp import WSMsgType, web
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.printops.const import CONF_API_KEY, CONF_URL, DOMAIN

from .conftest import (
    FIRMWARE_PAYLOAD,
    MAINTENANCE_PAYLOAD,
    PLUG_STATUS_PAYLOAD,
    PLUGS_PAYLOAD,
    PRINTERS_PAYLOAD,
    QUEUE_PAYLOAD,
    STATUS_PAYLOAD,
)


def _get_entity(hass: HomeAssistant, platform: str, entity_id: str):
    return hass.data[platform].get_entity(entity_id)


async def _setup(hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api) -> None:
    mock_api()
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()


async def test_websocket_push_updates_entities(hass: HomeAssistant, aiohttp_server, socket_enabled) -> None:
    """printer_status pushes update entities without waiting for the poll."""
    async def ws_handler(request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_json(
            {
                "type": "printer_status",
                "printer_id": 1,
                "data": {**STATUS_PAYLOAD, "progress": 99.0},
            }
        )
        async for msg in ws:
            if msg.type == WSMsgType.CLOSE:
                break
        return ws

    app = web.Application()

    def _json(payload):
        async def handler(request: web.Request) -> web.Response:
            return web.json_response(payload)

        return handler

    app.router.add_get("/api/v1/system/health", _json({"status": "ok"}))
    app.router.add_get("/api/v1/printers/", _json(PRINTERS_PAYLOAD))
    app.router.add_get("/api/v1/printers/1/status", _json(STATUS_PAYLOAD))
    app.router.add_get("/api/v1/printers/1/cover", _json({}))
    app.router.add_get("/api/v1/queue/", _json(QUEUE_PAYLOAD))
    app.router.add_get("/api/v1/smart-plugs/", _json(PLUGS_PAYLOAD))
    for plug in PLUGS_PAYLOAD:
        app.router.add_get(f"/api/v1/smart-plugs/{plug['id']}/status", _json(PLUG_STATUS_PAYLOAD))
    app.router.add_get("/api/v1/maintenance/overview", _json(MAINTENANCE_PAYLOAD))
    app.router.add_get("/api/v1/firmware/updates", _json(FIRMWARE_PAYLOAD))
    app.router.add_post("/api/v1/auth/ws-token", _json({"token": "test-token"}))
    app.router.add_get("/api/v1/ws", ws_handler)
    server = await aiohttp_server(app)

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="PrintOps (local)",
        data={CONF_URL: f"http://{server.host}:{server.port}", CONF_API_KEY: "bb_test"},
        unique_id=f"ws:{server.port}",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.x1c_progress").state == "42.5"

    for _ in range(200):
        if hass.states.get("sensor.x1c_progress").state == "99.0":
            break
        await asyncio.sleep(0.05)
    assert hass.states.get("sensor.x1c_progress").state == "99.0"

    await hass.config_entries.async_unload(entry.entry_id)


async def test_websocket_token_rejected_falls_back_to_polling(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """Without the websocket permission the integration keeps polling."""
    await _setup(hass, mock_config_entry, mock_api)
    assert hass.states.get("sensor.x1c_progress").state == "42.5"
    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]
    assert hass.states.get("sensor.x1c_state").state == "running"
    assert coordinator.last_update_success is True


async def test_websocket_handler_ignores_junk(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """Unknown types, unknown printers and malformed payloads are ignored."""
    from custom_components.printops.ws import PrintOpsWebSocket

    await _setup(hass, mock_config_entry, mock_api)
    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]
    ws = PrintOpsWebSocket(hass, coordinator)

    progress = hass.states.get("sensor.x1c_progress").state
    ws._handle_message({"type": "queue_changed"})
    ws._handle_message({"type": "printer_status", "printer_id": "1", "data": STATUS_PAYLOAD})
    ws._handle_message({"type": "printer_status", "printer_id": 999, "data": STATUS_PAYLOAD})
    await hass.async_block_till_done()
    assert hass.states.get("sensor.x1c_progress").state == progress


async def test_status_and_control_entities(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """Speed select, clear-plate button, fans and status details."""
    await _setup(hass, mock_config_entry, mock_api)

    assert hass.states.get("select.x1c_print_speed").state == "standard"
    assert hass.states.get("binary_sensor.x1c_awaiting_plate_clear").state == "off"
    assert hass.states.get("button.x1c_clear_plate") is not None
    assert hass.states.get("sensor.x1c_chamber_target").state == "45"
    assert hass.states.get("sensor.x1c_active_nozzle").state == "left"
    assert hass.states.get("sensor.x1c_active_tray").state == "4"
    assert hass.states.get("sensor.x1c_cooling_fan_speed").state == "60"
    assert hass.states.get("sensor.x1c_auxiliary_fan_speed").state == "40"
    assert hass.states.get("sensor.x1c_chamber_fan_speed").state == "30"
    assert hass.states.get("sensor.x1c_heatbreak_fan_speed").state == "80"
    assert hass.states.get("sensor.x1c_ams_b_drying_status").state == "2"
    assert hass.states.get("sensor.x1c_ams_b_drying_target_temperature").state == "65"

    # Maintenance and firmware
    assert hass.states.get("sensor.x1c_maintenance_due").state == "1"
    assert hass.states.get("sensor.x1c_maintenance_warnings").state == "2"
    firmware = hass.states.get("binary_sensor.x1c_firmware_update")
    assert firmware.state == "on"
    assert firmware.attributes["latest_version"] == "01.10.00.00"

    # Next queue item carries the id the queue services need
    nxt = hass.states.get("sensor.printops_next_queue_item")
    assert nxt.state == "Benchy plate 2"
    assert nxt.attributes["id"] == 11
    assert nxt.attributes["waiting_reason"] == "Waiting for a free printer"


async def test_select_speed_and_clear_plate(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """The select switches the speed mode; the button clears the plate."""
    await _setup(hass, mock_config_entry, mock_api)
    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]

    speed_calls: list[int] = []
    original = coordinator.client.async_set_print_speed

    async def _spy_speed(printer_id, mode):
        speed_calls.append(mode)
        return await original(printer_id, mode)

    coordinator.client.async_set_print_speed = _spy_speed

    select = _get_entity(hass, "select", "select.x1c_print_speed")
    await select.async_select_option("sport")
    await hass.async_block_till_done()
    assert speed_calls == [3]
    with pytest.raises(ServiceValidationError):
        await select.async_select_option("warp")

    clear_calls: list[int] = []
    original_clear = coordinator.client.async_clear_plate

    async def _spy_clear(printer_id):
        clear_calls.append(printer_id)
        return await original_clear(printer_id)

    coordinator.client.async_clear_plate = _spy_clear

    button = _get_entity(hass, "button", "button.x1c_clear_plate")
    await button.async_press()
    await hass.async_block_till_done()
    assert clear_calls == [1]


async def test_plug_entities_and_switch(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """Power/energy sensors, a switch for controllable plugs, none for MQTT."""
    await _setup(hass, mock_config_entry, mock_api)

    assert hass.states.get("sensor.printer_plug_power").state == "123.5"
    assert hass.states.get("sensor.printer_plug_energy_today").state == "1.25"
    assert hass.states.get("sensor.printer_plug_energy_total").state == "42.0"
    assert hass.states.get("binary_sensor.mqtt_plug_power") is not None

    # MQTT plugs are monitor-only
    assert hass.states.get("switch.mqtt_plug_power_switch") is None
    switch_state = hass.states.get("switch.printer_plug_power_switch")
    assert switch_state.state == "on"

    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]
    control_calls: list[str] = []
    original = coordinator.client.async_control_plug

    async def _spy_control(plug_id, action):
        control_calls.append((plug_id, action))
        return await original(plug_id, action)

    coordinator.client.async_control_plug = _spy_control

    switch = _get_entity(hass, "switch", "switch.printer_plug_power_switch")
    await switch.async_turn_on()
    await hass.async_block_till_done()
    assert control_calls == [(5, "on")]

    # The printer is printing — switching off is blocked.
    with pytest.raises(HomeAssistantError, match="blocked"):
        await switch.async_turn_off()
    assert control_calls == [(5, "on")]


async def test_plug_turn_off_allowed_when_idle(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """Without a running print the plug can be switched off."""
    from .conftest import STATUS_PAYLOAD

    mock_api(status_payload={**STATUS_PAYLOAD, "state": "FINISH"})
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    switch = _get_entity(hass, "switch", "switch.printer_plug_power_switch")
    await switch.async_turn_off()
    await hass.async_block_till_done()


async def test_drying_services(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """Drying start/stop target the AMS device."""
    await _setup(hass, mock_config_entry, mock_api)

    device_reg = dr.async_get(hass)
    ams_device = device_reg.async_get_device(identifiers={(DOMAIN, "00M09A3B2C00123_ams_1")})
    assert ams_device is not None

    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]
    start_calls: list[tuple] = []
    stop_calls: list[tuple] = []

    async def _spy_start(printer_id, ams_id, temp, duration, filament="", rotate_tray=False):
        start_calls.append((printer_id, ams_id, temp, duration, rotate_tray))

    async def _spy_stop(printer_id, ams_id):
        stop_calls.append((printer_id, ams_id))

    coordinator.client.async_start_drying = _spy_start
    coordinator.client.async_stop_drying = _spy_stop

    await hass.services.async_call(
        DOMAIN,
        "start_drying",
        {"device_id": ams_device.id, "temp": 55, "duration": 6},
        blocking=True,
    )
    await hass.services.async_call(DOMAIN, "stop_drying", {"device_id": ams_device.id}, blocking=True)
    await hass.async_block_till_done()
    assert start_calls == [(1, 1, 55, 6, False)]
    assert stop_calls == [(1, 1)]

    # Out-of-range values are rejected before any API call
    with pytest.raises(HomeAssistantError, match="Temperature must be"):
        await hass.services.async_call(
            DOMAIN, "start_drying", {"device_id": ams_device.id, "temp": 40}, blocking=True
        )
    with pytest.raises(HomeAssistantError, match="Duration must be"):
        await hass.services.async_call(
            DOMAIN, "start_drying", {"device_id": ams_device.id, "duration": 30}, blocking=True
        )

    # A printer device is not an AMS unit
    printer_device = device_reg.async_get_device(identifiers={(DOMAIN, "00M09A3B2C00123")})
    with pytest.raises(HomeAssistantError, match="not a PrintOps AMS unit"):
        await hass.services.async_call(
            DOMAIN, "stop_drying", {"device_id": printer_device.id}, blocking=True
        )


async def test_control_actions_report_api_errors(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """Auth and connection failures surface as HomeAssistantError."""
    from custom_components.printops.api import PrintOpsAuthError, PrintOpsError

    await _setup(hass, mock_config_entry, mock_api)
    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]

    async def _auth_fail(*args, **kwargs):
        raise PrintOpsAuthError("rejected")

    async def _conn_fail(*args, **kwargs):
        raise PrintOpsError("boom")

    button = _get_entity(hass, "button", "button.x1c_clear_plate")
    select = _get_entity(hass, "select", "select.x1c_print_speed")
    switch = _get_entity(hass, "switch", "switch.printer_plug_power_switch")

    for action in (
        lambda: button.async_press(),
        lambda: select.async_select_option("silent"),
        lambda: switch.async_turn_on(),
    ):
        coordinator.client.async_clear_plate = _auth_fail
        coordinator.client.async_set_print_speed = _auth_fail
        coordinator.client.async_control_plug = _auth_fail
        with pytest.raises(HomeAssistantError, match="rejected"):
            await action()

        coordinator.client.async_clear_plate = _conn_fail
        coordinator.client.async_set_print_speed = _conn_fail
        coordinator.client.async_control_plug = _conn_fail
        with pytest.raises(HomeAssistantError, match="boom"):
            await action()
    await hass.async_block_till_done()


async def test_websocket_backs_off_and_stops(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api, monkeypatch
) -> None:
    """Token failures back off; stop requests end the loop."""
    from custom_components.printops.api import PrintOpsConnectionError
    from custom_components.printops.ws import PrintOpsWebSocket

    await _setup(hass, mock_config_entry, mock_api)
    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]
    ws = PrintOpsWebSocket(hass, coordinator)

    token_calls: list[int] = []

    async def _failing_token():
        token_calls.append(1)
        raise PrintOpsConnectionError("unreachable")

    async def _stop_sleep(backoff: float) -> None:
        ws._stopping = True

    coordinator.client.async_get_ws_token = _failing_token
    monkeypatch.setattr(ws, "_async_backoff_sleep", _stop_sleep)

    await ws._async_run()
    assert len(token_calls) == 1

    # A valid token but a failing connect also backs off instead of crashing.
    import aiohttp

    async def _token():
        return "token"

    class _FailingSession:
        def ws_connect(self, *args, **kwargs):
            raise aiohttp.ClientError("no websocket")

    monkeypatch.setattr(coordinator.client, "async_get_ws_token", _token)
    monkeypatch.setattr("custom_components.printops.ws.async_get_clientsession", lambda hass: _FailingSession())
    monkeypatch.setattr(ws, "_async_backoff_sleep", _stop_sleep)
    ws._stopping = False
    await ws._async_run()
    assert True


async def test_maintenance_fetch_failures_degrade(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_api
) -> None:
    """Maintenance/firmware fetch errors degrade to empty data."""
    from custom_components.printops.api import PrintOpsAuthError, PrintOpsError

    await _setup(hass, mock_config_entry, mock_api)
    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]

    async def _auth_fail():
        raise PrintOpsAuthError("no")

    async def _fail():
        raise PrintOpsError("no")

    assert await coordinator._async_fetch_quietly("m", _auth_fail, default=[]) == []
    assert await coordinator._async_fetch_quietly("m", _fail, default=[]) == []
