# Plan: ha-printops V1 implementation

Spec: `SPEC.md` (approved; decisions recorded in "Decisions" section).

## Components and dependencies
```
api.py (REST client) ──┬──> config_flow.py (validate via GET /api/v1/system/health)
                       ├──> coordinator.py (DataUpdateCoordinator, printers+status+queue+plugs)
                       └──> models.py (typed dataclasses)
coordinator.py ────────┴──> entity.py → sensor.py / binary_sensor.py
__init__.py wires entry setup → coordinator → platforms
strings.json/translations ← config_flow.py
tests/ + .github/workflows ← everything
```

## Build order
1. Scaffold: hacs.json, manifest.json, const.py, models.py, api.py (+ ruff/pyproject)
2. config_flow.py + strings/translations
3. coordinator.py + __init__.py + entity.py
4. sensor.py + binary_sensor.py
5. tests (conftest with mocked API, config flow, coordinator, sensors)
6. CI (pytest workflow + HACS/hassfest validation workflow)
7. README + docs

## Risks / mitigations
- HA version drift breaks `pytest-homeassistant-custom-component` → pin
  `homeassistant` + matching `pytest-homeassistant-custom-component` in
  `requirements_test.txt`; CI matrix on one pinned HA version.
- API contract changes in PrintOps → all endpoint paths + field names in
  `api.py`/`models.py` only; tests use fixtures mirroring `PrinterStatus`.
- New printers appearing after setup → coordinator listener adds entities
  dynamically (`async_add_entities`).
- API key leakage → key lives only in the config entry; never logged.

## Parallel vs sequential
- Steps 1–4 are strictly sequential (each builds on the previous).
- tests (5) and CI (6) can be written alongside 4 but must run after it.
- README (7) last.

## Verification checkpoints
- After 2: config flow test green (mocked 200/401/timeout).
- After 4: sensor tests green with fixture payloads.
- After 6: CI green on PR; hassfest + HACS action pass.
- Manual: install into a dev HA container, add entry with real PrintOps URL +
  API key, devices/entities appear and update.
