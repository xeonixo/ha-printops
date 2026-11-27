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
  __init__.py          → entry setup/unload, coordinator wiring
  manifest.json        → domain printops, config_flow: true, iot_class: local_polling
  hacs.json            → (repo root) name, render_readme
  config_flow.py       → URL + API key, connection test against /api/v1/system or /api/v1/printers
  api.py               → thin async REST client (X-API-Key header, timeout, error mapping)
  coordinator.py       → DataUpdateCoordinator, 30 s scan interval
  const.py             → DOMAIN, CONF_* keys, defaults
  entity.py            → PrintOpsEntity base (device_info per printer)
  sensor.py            → printer state, progress, remaining time, current file, temps, wifi, hms count, queue length
  binary_sensor.py     → online, printing, door, chamber light, sdcard, plug state
  strings.json + translations/en.json (de.json later)
tests/
  conftest.py          → mock PrintOps API (aiohttp test server or aioresponses)
  test_config_flow.py  → happy path, wrong key, unreachable host
  test_sensor.py       → entity values from fixture payloads
  test_coordinator.py  → refresh, error → unavailable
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
- Write actions (start/pause/stop print, light) → V2 services via REST.
- Webhook-based push events instead of polling → V2.
- Camera entity → V2 (PrintOps camera proxy endpoints).
- MQTT support inside the integration → stays in PrintOps discovery layer.
- Energy sensors from smart plugs → V2 (V1 exposes plug on/off state only).
- German translation → V1.1.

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
- `GET /api/v1/printers/{id}/status` → `PrinterStatus` (`connected`, `state`, `progress`, `remaining_time`, `gcode_file`, `subtask_name`, `temperatures` dict with keys `nozzle`, `nozzle_target`, `nozzle_2`, `nozzle_2_target`, `bed`, `bed_target`, `chamber`, `chamber_target`, `wifi_signal`, `door_open`, `chamber_light`, `sdcard`, `timelapse`, `hms_errors`, `ams`, `layer_num`, `total_layers`, `stg_cur_name`)
- `GET /api/v1/queue/` → `list[PrintQueueItemResponse]` (`status`: `pending|printing|completed|failed|skipped|cancelled`, `printer_id`)
- `GET /api/v1/smart-plugs/` → `list[SmartPlugResponse]` (`id`, `name`, `last_state`, `printer_id`)
- 401/403 → invalid auth; connection errors → cannot connect.
