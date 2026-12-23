# Changelog

## [0.5.3] - 2026-12-23

### Fixed
- A WebSocket status push no longer drops the slow-cadence data — the
  "last print" sensor stayed unavailable after every push until the next
  slow refresh; the push now reuses the full coordinator data
  (dataclasses.replace)
- A single malformed WebSocket message (e.g. an AMS unit without an id)
  or a printer record can no longer kill the push task or fail the whole
  coordinator refresh
- A ws-token response without a token raises a typed PrintOpsError
  instead of a KeyError that terminated the WebSocket task
- Event entities are scoped per PrintOps instance: with two instances
  whose printers share server-local IDs, events no longer leak across
  instances
- The chamber light switch reports control failures as proper
  HomeAssistant errors (like every other control entity)
- pause/resume/stop print services validate their target schema;
  `ams_load`/`ams_unload` reject tray IDs outside 0-255
- The camera MJPEG proxy tolerates upstream read timeouts and refuses to
  forward a non-multipart response as a stream
- The config flow rejects non-http(s) URLs with a clear error message
  ("The URL must start with http:// or https://") instead of an opaque
  "unknown" failure; the options flow uses the public `config_entry`
  property (constructor pattern deprecated in 2025.12)
- The "preheating next job" binary sensor reports `off` instead of
  `unavailable` when the printer is connected without a pending preheat

### Changed
- Internal: shared `setup_coordinator_entities`/`call_printops` helpers
  replace the per-platform setup and error-handling boilerplate
  (~150 lines less code, behavior unchanged); the WebSocket log no
  longer includes the connection URL when reconnecting

## [0.5.2] - 2026-12-23

### Fixed
- The cover image is now served with the correct content type
  (`image/png`, matching what PrintOps returns) instead of Home
  Assistant's `image/jpeg` default — clients that pick a decoder from
  the `Content-Type` header (e.g. ESPHome `online_image` with
  `format: AUTO`) no longer misidentify PNG data as JPEG. The camera
  snapshot image now states its content type explicitly (`image/jpeg`)
- Plug devices are linked to the hub via `via_device_id` passed as a
  DeviceInfo keyword instead of deprecated mapping access, removing the
  "custom integration 'printops' sets `DeviceInfo['via_device_id']`"
  warning (mapping access stops working in Home Assistant 2027.12)

## [0.5.1] - 2026-12-23

### Added
- Live camera entity per printer (`camera.*_camera`): stills come from the
  snapshot endpoint and the HA camera card shows real live video — HA
  proxies PrintOps' MJPEG stream (`GET /printers/{id}/camera/stream`,
  same API key, no extra token needed)
- "Last print" sensor per printer: name of the most recent completed print
  with archive/run IDs, filename, completion time and total prints of that
  printer (from `GET /archives/last-per-printer` and the archives stats)
- Firmware update entity per printer (`update.*_firmware`) with the
  current/latest version and the version gap in HA's update UI. Info-only:
  PrintOps can upload firmware to the printer's SD card, but that route is
  admin-only (not available to API keys) and the install itself must be
  confirmed on the printer's screen
- AMS slot, external spool and active tray sensors expose the RFID and
  identification fields of the loaded filament: `filament_id`
  (`tray_id_name`), `preset_id` (`tray_info_idx`), `tag_uid`,
  `tray_uuid`, nozzle temperature range, drying recommendation and
  `tray_state` (9=empty, 10=spool present, 11=loaded)

## [0.5.0] - 2026-12-23

### Added
- Five event entities per printer: print started, print completed and
  print failed (WebSocket `print_start`/`print_complete`), printer error
  (HMS error transitions) and filament low (remaining filament drops
  below 20 %)
- Print control: pause, resume, stop, clear plate, clear errors (HMS),
  refresh status, connect and disconnect buttons
- Target-temperature number entities for nozzle, second nozzle, bed and
  chamber (chamber only when the printer supports a chamber heater)
- Controllable fan entities for part, auxiliary, second auxiliary and
  chamber fans (created when the printer reports them)
- Active-extruder select (dual-nozzle printers) and airduct-mode select
  (cooling/heating, supported models only)
- AMS filament backup switch; `ams_load`, `ams_unload` and
  `ams_unload_all` services targeting a printer or AMS device;
  `skip_objects` service to skip individual print objects
  (`GET /print/objects` provides the printable object IDs as
  attributes of the printable-objects sensor)
- New status sensors: next pause (layer and minutes), printable objects,
  left auxiliary fan speed and nozzle info; new binary sensors:
  camera enabled, camera stream active, wired network, preheating next
  job, local control available, queue preheat
- Current-print attributes plate/archive/run IDs; active-tray sensors
  expose expected/previous tray attributes
- Hub statistics sensors from `GET /archives/stats`: total, successful,
  failed and cancelled prints, total print time, total filament and
  total cost — plus an energy-today sensor from the energy history
  (fetched on a slow cadence, ~every 10 poll intervals)
- Camera snapshot image entity (`GET /camera/snapshot`) and camera
  activity binary sensors from `GET /camera/status`

## [0.4.0] - 2026-12-23

### Added
- Live updates: PrintOps `printer_status` WebSocket events update entities
  immediately; polling stays as fallback (API key needs the
  websocket-connect permission, otherwise it keeps polling)
- Build plate: `awaiting_plate_clear` binary sensor and a clear-plate button
- "Next queue item" sensor with name, ID and waiting reason (the ID for the
  queue services)
- Smart plugs: power and energy (today/total) sensors per plug plus a switch
  for controllable plugs (Tasmota/HA/REST; MQTT plugs stay monitor-only);
  switching off a printing printer's power plug is blocked
- Print speed select (silent/standard/sport/ludicrous), fan speed sensors
  (cooling/auxiliary/chamber/heatbreak), chamber target temperature,
  active nozzle and active tray sensors
- AMS drying: drying status and target temperature sensors per unit and
  `start_drying` / `stop_drying` services (target the AMS device)
- Maintenance overview (due/warning counts) and firmware-update binary
  sensor per printer, fetched every ~5 minutes with error tolerance
- Second nozzle sensors (`nozzle_2` temperature/target) on dual-nozzle printers,
  created only when the printer reports the keys
- External spool sensors (`vt_tray`), one per spool, with the same attributes
  as AMS slots
- Cover image entity of the current print (`GET /printers/{id}/cover`); its
  timestamp updates when a new print starts. The route accepts the
  integration's `X-API-Key` (verified against the PrintOps source:
  the media-token check falls back to header auth) and answers 404 when no
  print is running
- HMS error sensor attributes now include `description`, `severity` and
  `full_code` per error (was: code only)
- AMS slot and external spool sensors expose the filament name
  (`tray_sub_brands`, attribute `filament`)

### Fixed
- AMS and slot entities are now created whenever the AMS reports data, not
  only on the first refresh — an AMS that connects later (or a printer that
  was offline at startup) no longer stays without entities
- A disconnected printer no longer shows stale PrintOps status as live data:
  all printer entities except the online binary sensor become unavailable
  while `connected` is false (PrintOps keeps serving the last status —
  verified against the PrintOps source)
- Unique IDs are scoped to the PrintOps instance (config entry prefix), so a
  second PrintOps instance gets its own entities; existing entity IDs and
  history are migrated in place (config entry version 1 → 2)
- `start_queue_item` and `cancel_queue_item` accept an optional device/entity
  target to pick the PrintOps instance; without a target the first
  configured instance is used, as before
- Each AMS unit is its own device (named after the PrintOps convention,
  e.g. "X1C AMS-A", HT modules "HT-A"), so multiple units are distinguishable;
  entity IDs of existing entities do not change
- Plug devices use `via_device_id` on Home Assistant versions that support it
  (fixes the `via_device` deprecation warning, removal announced for HA
  2027.8; the legacy key is kept for HA < 2025.12)

## [0.3.0] - 2026-11-27

### Added
- Brand images in `brand/` following the Home Assistant 2026.3 local-brand
  schema: `icon.png`, `dark_icon.png`, `logo.png`, `dark_logo.png` plus `@2x`
  variants — the integration icon and logo now show in the HA UI and HACS
  marketplace without the brands repository
- Dark-theme logo variant (white text) and light-theme logo variant (dark text)

### Changed
- Brand icon regenerated from the 512px source (no upscaling)

## [0.2.0] - 2026-11-27

### Added
- Control services: `pause_print`, `resume_print`, `stop_print`,
  `set_chamber_light`, `set_print_speed` (target a printer device),
  `start_queue_item`, `cancel_queue_item`
- Chamber light switch per printer
- AMS sensors: humidity, temperature, drying time remaining, one sensor per
  slot (filament type or `empty`, with color/remaining attributes)
- German translation (`translations/de.json`)
- PrintOps brand icon, `icons.json` entity icons
- GitHub Actions: pytest with coverage, HACS + hassfest validation

### Fixed
- HACS validation: repository topics, MIT license, 256x256 brand assets
- hassfest: manifest key order, device selector on service fields, quoted
  YAML names, no URLs in translation strings
- Test suite runs against newer Home Assistant versions (tolerant
  `AsyncResolver` patch)

## [0.1.0] - 2026-11-27

- Initial release: config flow (URL + API key, re-auth, options flow with
  poll interval), one device per printer with state/progress/temperature/
  fan/WiFi/HMS/layer sensors, online/printing/door/light/SD/timelapse binary
  sensors, smart plug power sensors, queue sensor, dynamic entity discovery
  for new printers
