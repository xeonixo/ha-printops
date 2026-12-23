# ha-printops

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://hacs.xyz/)

A [Home Assistant](https://www.home-assistant.io/) custom integration for
[PrintOps](https://github.com/ichwars/PrintOps). It brings your printers into
Home Assistant via the PrintOps REST API — no MQTT broker required.

## Features

- One device per printer with sensors: state, stage, progress, remaining time,
  current print, nozzle/bed/chamber temperatures, WiFi signal, HMS errors,
  layer — plus nozzle 2 temperature/target on dual-nozzle printers
  (created only when the printer reports `nozzle_2`). While a printer is
  disconnected, all its entities except the online binary sensor go
  unavailable, so stale status is never mistaken for live data
- Binary sensors: online, printing, door open, chamber light, SD card, timelapse
- Switch: chamber light
- AMS units are separate devices (named after the PrintOps convention, e.g.
  "X1C AMS-A", HT modules "HT-A") with humidity, temperature, drying time and
  one sensor per slot (filament type or `empty`, with
  color/remaining/filament-name attributes). Entities appear as soon as the
  AMS reports data, even if it connects after Home Assistant starts
- External spools (`vt_tray`): one sensor per spool with the same attributes
  as AMS slots, created only when the printer reports them
- Cover image of the current print (`image.*_cover_image`), fetched from
  PrintOps `GET /printers/{id}/cover`; its timestamp updates when a new
  print starts so clients know when to reload
- HMS error sensor attributes: `code`, `description`, `severity`
  (1=error, 2=warning, 3=notice) and `full_code` for each error
- Hub device with a queue sensor (pending/printing counts) and a "next queue
  item" sensor (name, ID, waiting reason — the ID for the queue services)
- Live updates: PrintOps pushes `printer_status` events over a WebSocket
  (`/api/v1/ws`), so entities react immediately; polling stays as fallback.
  Needs the websocket-connect permission on the API key — without it the
  integration silently keeps polling
- Build plate: "awaiting plate clear" binary sensor and a clear-plate button
  that releases the next queued print
- Smart plugs: power (W) and energy (today/total, kWh) sensors from the plug
  status endpoint, plus a switch per controllable plug (Tasmota/HA/REST).
  MQTT plugs stay monitor-only. Switching off a printing printer's power
  plug is blocked
- Print speed select (silent/standard/sport/ludicrous), fan speed sensors
  (cooling, auxiliary, chamber, heatbreak), chamber target temperature,
  active nozzle and active tray slot
- AMS drying: drying status and target temperature per unit, plus
  `printops.start_drying` / `stop_drying` services (target the AMS device)
- Maintenance overview (due/warning counts) and a firmware-update
  binary sensor per printer, refreshed every ~5 minutes
- Smart plugs as power binary sensors
- Events for automations: print started, print completed, print failed,
  printer error (new HMS error) and filament low (remaining drops below
  20 %) — one event entity per printer, usable as automation triggers
- Print control: pause/resume/stop, clear plate, clear HMS errors,
  refresh status, connect and disconnect buttons
- Target temperatures as number entities (nozzle, second nozzle, bed,
  chamber) and controllable fans (part, auxiliary, second auxiliary,
  chamber) — created only for what the printer reports
- Active extruder select (dual-nozzle printers) and airduct-mode select
  (cooling/heating, supported models)
- AMS: filament backup switch, `ams_load`/`ams_unload`/`ams_unload_all`
  services; `skip_objects` service to skip individual print objects
  (the printable-objects sensor lists the available object IDs)
- Additional status entities: next pause (layer/minutes), printable
  objects, nozzle info, camera enabled, camera stream active, wired
  network, preheating next job, local control available; camera snapshot
  image entity (`image.*_camera_snapshot`)
- Live camera entity per printer (`camera.*_camera`): stills from the
  snapshot endpoint, live video via HA's MJPEG proxy
  (`GET /printers/{id}/camera/stream` — the same API key works, no stream
  token needed). For best quality PrintOps also offers an opt-in RTSP
  passthrough usable with HA's generic camera platform; the integration's
  own camera entity needs no configuration
- "Last print" sensor per printer: name of the most recent completed
  print with archive/run IDs, filename, completion time and total prints
  of that printer (from `GET /archives/last-per-printer`)
- Firmware update entity per printer (`update.*_firmware`) showing the
  version gap in HA's update UI. Info-only: PrintOps' firmware upload is
  admin-only and the install is confirmed on the printer's screen; the
  existing binary sensor remains
- AMS slot, external spool and active tray sensors expose the RFID and
  identification fields of the loaded filament: `filament_id`,
  `preset_id`, `tag_uid`, `tray_uuid`, nozzle temperature range, drying
  recommendation and tray state (9=empty, 10=spool present, 11=loaded)
- PrintOps statistics on the hub device: total/successful/failed/cancelled
  prints, total print time, total filament, total cost and energy today
  (from the archives stats, refreshed slowly in the background)
- Config flow (URL + API key), re-authentication when the key changes, options
  flow for the poll interval (default 30 s; only a fallback — status changes
  arrive via the PrintOps WebSocket within milliseconds)
- Services for automations: `printops.pause_print`, `resume_print`,
  `stop_print`, `set_chamber_light`, `set_print_speed`, `start_queue_item`,
  `cancel_queue_item`, `start_drying`, `stop_drying`, `ams_load`,
  `ams_unload`, `ams_unload_all`, `skip_objects` (printer services
  target the printer device; drying services target the AMS device). With
  more than one PrintOps instance, `start_queue_item`/`cancel_queue_item`
  accept an optional device/entity target to select the instance
- Multiple PrintOps instances are supported: all entity unique IDs are
  scoped to the instance (existing entities are migrated automatically)
- English and German UI

### API key scopes

Reading needs the **read status** scope (`can_read_status`); the cover image
uses the same permission. WebSocket live updates additionally need the
**websocket connect** permission — without it the integration falls back to
30 s polling. The control
services additionally need **control printer** (`can_control_printer`)
and, for queue item start/cancel, **queue** (`can_queue`). The statistics
and energy-today sensors need **read stats** (`stats:read`); without it they
stay unavailable. Create the key in
PrintOps under Settings → API keys.

If you prefer MQTT: PrintOps itself can publish Home Assistant MQTT discovery
messages (Settings → Network → MQTT publishing) — see the PrintOps docs. The two
approaches can be used side by side.

## Installation

1. Add this repository as a **Custom Repository** in HACS
   (category: Integration), or install manually by copying
   `custom_components/printops` into your HA `custom_components` folder.
2. Restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration → PrintOps**.
4. Enter your PrintOps URL (e.g. `http://printops.local:8080`) and an API key.

### Creating an API key in PrintOps

Settings → API keys → create a key with the **read status** scope
(`can_read_status`). The key is sent as `X-API-Key` header and stored only in
HA's config entry.

## Development

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements_test.txt
pytest tests/ -q --cov=custom_components/printops
ruff check custom_components/ tests/
```

See [SPEC.md](SPEC.md) for the full specification and [tasks/plan.md](tasks/plan.md)
for the implementation plan.

## License

MIT
