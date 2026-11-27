# ha-printops

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://hacs.xyz/)

A [Home Assistant](https://www.home-assistant.io/) custom integration for
[PrintOps](https://github.com/ichwars/PrintOps). It brings your printers into
Home Assistant via the PrintOps REST API — no MQTT broker required.

## Features

- One device per printer with sensors: state, stage, progress, remaining time,
  current print, nozzle/bed/chamber temperatures, WiFi signal, HMS error count,
  layer
- Binary sensors: online, printing, door open, chamber light, SD card, timelapse
- Switch: chamber light
- AMS units: humidity, temperature, drying time, and one sensor per slot
  (filament type or `empty`, with color/remaining attributes)
- Hub device with a queue sensor (pending/printing counts)
- Smart plugs as power binary sensors
- Config flow (URL + API key), re-authentication when the key changes, options
  flow for the poll interval (default 30 s)
- Services for automations: `printops.pause_print`, `resume_print`,
  `stop_print`, `set_chamber_light`, `set_print_speed`, `start_queue_item`,
  `cancel_queue_item` (printer services target the printer device)
- English and German UI

### API key scopes

Reading needs the **read status** scope (`can_read_status`). The control
services additionally need **control printer** (`can_control_printer`) and,
for queue item start/cancel, **queue** (`can_queue`). Create the key in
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
