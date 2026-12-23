# Spec: ha-printops — Home Assistant Custom Integration for PrintOps — V1

## Objective
A HACS-installable Home Assistant custom integration (`printops`) that brings
PrintOps data into HA without MQTT: printers as devices with live state,
progress, temperatures and queue, plus energy from smart plugs. It complements
the MQTT-discovery layer that lives inside PrintOps itself (see
`PrintOps/spec/SPEC-mqtt-discovery.md`) — this repo talks to the PrintOps
REST API with a scoped API key (`bb_...`, header `X-API-Key`).

User story: install via HACS, enter PrintOps URL + API key in a config flow,
get one device per printer with sensors — no YAML, no MQTT broker required.

V1 is read-only (sensors/binary_sensors + events). Controlling prints from HA
is explicitly out of scope for V1.

## Tech Stack
- Python 3.12+, Home Assistant core APIs (`homeassistant` package,
  `DataUpdateCoordinator`, config flow via `config_entries`)
- `aiohttp` through HA's shared session; no extra network libs
- HACS: `hacs.json`, `manifest.json` with `integration_type: hub`
- Tests: `pytest` + `pytest-homeassistant-custom-component`, `pytest-aiohttp`
- CI: GitHub Actions — hassfest validation + HACS action + pytest
- License: MIT (proposal — confirm)

## Commands
```
# setup
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements_test.txt

# test
pytest tests/ -q
pytest tests/ --cov=custom_components/printops --cov-report=term-missing

# validation
hassfest --action validate   # via hassfest action in CI
python -m script.hassfest    # local equivalent

# lint
hatch run lint:all  or  ruff check custom_components/ tests/
```

## Project Structure
```
custom_components/printops/
  __init__.py          → entry setup/unload, coordinator + WebSocket wiring, services, v1→2 migration
  manifest.json        → domain printops, config_flow: true, iot_class: local_polling
  hacs.json            → (repo root) name, render_readme
  config_flow.py       → URL + API key, connection test against /api/v1/system or /api/v1/printers
  api.py               → thin async REST/WS-token client (X-API-Key header, timeout, error mapping)
  coordinator.py       → DataUpdateCoordinator, 30 s scan interval (fallback), slow maintenance/firmware cycle
  ws.py                → live `printer_status` push via /api/v1/ws, backoff reconnect
  const.py             → DOMAIN, CONF_* keys, defaults
  entity.py            → entity bases (printer, hub, AMS device, plug)
  sensor.py            → printer state/progress/temps/fans/queue/plug energy/maintenance sensors, dynamic discovery
  binary_sensor.py     → online, printing, door, chamber light, sdcard, timelapse, plate clear, firmware update, plug state
  switch.py            → chamber light switch, smart plug switch (off blocked while printing)
  select.py            → print speed (silent/standard/sport/ludicrous)
  button.py            → clear build plate
  image.py             → cover image of the current print
  strings.json + translations/en.json, de.json
tests/
  conftest.py          → mock PrintOps API (aioresponses) + real WS test server
  test_config_flow.py, test_init.py, test_services.py, test_extra_entities.py, test_issue2.py, test_issue3.py
README.md              → HACS badge, setup, screenshots
SPEC.md                → this file
```

## Code Style
- HA conventions: `async` everywhere, `ConfigEntry` + `ConfigFlow` with
  `async_step_user`, entities keyed by stable `unique_id`
  (`{entry_id}_{printer_serial}_{key}`), `device_info` with
  `identifiers={(DOMAIN, serial)}`, manufacturer "PrintOps".
- API client returns typed dataclasses; coordinator maps them to entity state.
- All user-facing strings in `strings.json` + `translations/en.json`.

## Testing Strategy
- Unit tests with `pytest-homeassistant-custom-component` and a mocked API
  (aioresponses): config flow (success, invalid auth 401, connection error),
  coordinator refresh, each sensor's value/attributes from fixture JSON,
  unavailable on coordinator error.
- Coverage target: ≥ 90 % on `custom_components/printops`.
- CI runs hassfest + HACS validation + pytest on every PR.

## Boundaries
- Always: tests green before merge; hassfest/HACS validation in CI; no API
  keys or URLs in fixtures/logs; stable unique_ids.
- Ask first: new services (anything that writes to PrintOps), new entity
  types beyond sensor/binary_sensor, changing the config entry schema.
- Never: commit real tokens; poll faster than 15 s; store the API key
  anywhere except HA's config entry (encrypted at rest by HA).

## Success Criteria
- HACS lists the integration; after entering URL + API key the config flow
  validates against a live PrintOps and creates one device per printer.
- Sensors show live values and become unavailable when PrintOps is
  unreachable; `pytest` suite ≥ 90 % coverage, hassfest clean.
- README documents setup; MQTT-discovery alternative is cross-linked.

## Out of Scope (Deferred)
- Webhook-based push events instead of polling → superseded: the WebSocket
  (`/api/v1/ws`) now provides live updates with polling fallback.
- Camera *stream* entity → implemented in 0.5.1: the camera entity
  proxies PrintOps' MJPEG stream (`GET /printers/{id}/camera/stream`,
  accepts the same `X-API-Key`); the RTSP passthrough stays in PrintOps'
  own discovery layer. Spool/filament inventory entities → deferred
  (issue #5, not requested).
- MQTT support inside the integration → stays in PrintOps' discovery layer.
- Energy sensors from smart plugs → implemented (power, today/total kWh).
- German translation → implemented in 0.2.0.

## Decisions (resolved — owner has no HA background, decided by best practice)
1. Repo name: `ha-printops` (matches ha-bambulab naming).
2. License: MIT.
3. Minimum HA version: 2025.1.0 (hacs.json `homeassistant` key; matches the
   pinned test environment `homeassistant==2025.1.x`).
4. Poll interval: default 30 s, configurable 10–300 s via options flow.
5. REST-only in V1; MQTT stays in PrintOps' own discovery layer.

## API Contract (PrintOps REST, API key scope `can_read_status`, header `X-API-Key: bb_...`)
- `GET /api/v1/system/health` → config-flow validation (200 = reachable + valid key)
- `GET /api/v1/printers/` → `list[PrinterResponse]` (`id`, `name`, `serial_number`, `model`, `firmware_version`, `nozzle_count`)
- `GET /api/v1/printers/{id}/status` → `PrinterStatus` (all fields below incl. `nozzle_2`/`nozzle_2_target`, `chamber_target`, fan speeds, `speed_level`, `active_extruder`, `tray_now`, `awaiting_plate_clear`, `hms_errors` with `description`/`severity`/`full_code`, `ams` (incl. `dry_status`/`dry_target_temp`), `vt_tray`)
- `GET /api/v1/printers/{id}/cover` → cover image bytes (media-token route that accepts `X-API-Key`; 404 when no print runs)
- `GET /api/v1/queue/` → `list[PrintQueueItemResponse]` (`status`, `printer_id`, `archive_name`, `waiting_reason`)
- `GET /api/v1/smart-plugs/` → `list[SmartPlugResponse]` (`id`, `name`, `last_state`, `printer_id`, `plug_type`, `controls_printer_power`)
- `GET /api/v1/smart-plugs/{id}/status` → plug state + `energy` (`power`, `today`, `total`)
- `GET /api/v1/maintenance/overview` → per-printer `due_count`/`warning_count`
- `GET /api/v1/firmware/updates` → per-printer `update_available` with versions
- `POST /api/v1/auth/ws-token` + `WS /api/v1/ws` → live `printer_status` push (websocket-connect permission)
- Control (scope `can_control_printer`): `POST .../print/{pause,resume,stop}`, `chamber-light`, `print-speed`, `clear-plate`, `drying/{start,stop}`, `/smart-plugs/{id}/control`; queue (`can_queue`): `POST /queue/{id}/{start,cancel}`
- 0.5.0 control additions (verified against PrintOps source):
  `POST .../fan-speed?fan=part|aux|aux2|chamber&speed=0-100`,
  `POST .../temperature/{nozzle|bed|chamber}?target=`,
  `POST .../{connect,disconnect,refresh-status}`,
  `POST .../select-extruder?extruder=0|1`,
  `POST .../airduct-mode?mode=cooling|heating`,
  `POST .../hms/clear`,
  `GET .../print/objects` + `POST .../print/skip-objects?object_ids=`,
  `POST /ams/{load,unload,unload-all}` + `POST /ams-backup?enabled=`
  (AMS load/unload per printer route)
- Camera: `GET .../camera/snapshot` (JPEG bytes),
  `GET .../camera/status` (`active`, `has_frames`, `seconds_since_frame`)
  and `GET .../camera/stream?fps=` (MJPEG,
  `multipart/x-mixed-replace; boundary=frame` — accepts `X-API-Key` or a
  stream token; HA proxies it via `handle_async_mjpeg_stream`)
- Statistics (`stats:read`): `GET /archives/stats` (print counts, print
  time, filament, cost, energy totals; `prints_by_printer` keyed by
  printer ID) and
  `GET /archives/energy-history?bucket=hour|day&date_from&tz` —
  fetched on a slow cadence (~10 poll ticks) for the hub statistics and
  energy-today sensors
- History: `GET /archives/last-per-printer` → `list[PrinterLastPrint]`
  (`printer_id`, `archive_id`, `run_id`, `filename`, `print_name`,
  `completed_at`) — source of the per-printer "last print" sensor
- Firmware: `GET /firmware/updates` (per-printer `current_version`/
  `latest_version`); the upload trigger
  `POST /firmware/updates/{id}/upload` is **admin-only** (not mapped to
  any API-key scope), so the update entity is info-only
- WS events: `print_start` / `print_complete` (data includes `status`;
  "failed" maps to the print-failed event)
- 401/403 → invalid auth; connection errors → cannot connect.
