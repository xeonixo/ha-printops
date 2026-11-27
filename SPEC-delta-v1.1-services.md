# Spec Delta: control services + chamber light switch + German — V1.1

Status: implemented

## Objective
Let HA automations control PrintOps, not just observe it: pause/resume/stop
print, chamber light, print speed, queue item start/cancel.

## Current Behavior
V1 is read-only (sensors/binary sensors via polling).

## New Behavior
- Services (domain `printops`): `pause_print`, `resume_print`, `stop_print`,
  `set_chamber_light(on)`, `set_print_speed(mode 1-4)` — all target a printer
  device; `start_queue_item(item_id, skip_filament_check)`,
  `cancel_queue_item(item_id)`.
- REST calls: POST `/api/v1/printers/{id}/print/pause|resume|stop`,
  `/chamber-light?on=…`, `/print-speed?mode=…`, `/queue/{id}/start?skip_filament_check=…`,
  `/queue/{id}/cancel`. API key needs scope `can_control_printer` (printer
  control) and `can_queue` (queue ops); 401/403 → `ConfigEntryAuthFailed` on
  poll, `HomeAssistantError` on service calls.
- `switch` platform: chamber light per printer (turn_on/off → POST + refresh).
- German translation (`translations/de.json`).

## Success Criteria
- Services callable from the HA automation editor with device picker; they hit
  the right PrintOps endpoints and refresh the coordinator afterwards.
- Switch toggles the light and reflects state on next poll.
- 14 tests green, coverage ≥ 90 %, ruff clean.

## Boundaries
- Deltas only; V1 read behavior unchanged.
- Never log the API key; service errors surface as HomeAssistantError.

## Out of Scope (still deferred)
- Webhook push events, camera entity, energy sensors, nozzle/bed temperature
  setpoints, AMS drying control.
