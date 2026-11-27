# Changelog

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
