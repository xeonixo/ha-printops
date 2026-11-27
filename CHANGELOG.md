# Changelog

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
