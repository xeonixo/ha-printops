"""Number entities for PrintOps temperature targets."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import PrintOpsConfigEntry
from .coordinator import PrintOpsDataUpdateCoordinator
from .entity import PrintOpsPrinterEntity, call_printops, setup_coordinator_entities


class PrintOpsTargetNumber(PrintOpsPrinterEntity, NumberEntity):
    """A settable temperature target (nozzle, bed or chamber)."""

    _attr_mode = NumberMode.BOX

    def __init__(
        self,
        coordinator: PrintOpsDataUpdateCoordinator,
        printer_id: int,
        translation_key: str,
        temp_key: str,
        minimum: int,
        maximum: int,
        set_fn,
    ) -> None:
        super().__init__(coordinator, printer_id)
        self._attr_translation_key = translation_key
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{printer_id}_{translation_key}"
        self._temp_key = temp_key
        self._attr_native_min_value = minimum
        self._attr_native_max_value = maximum
        self._attr_native_step = 1
        self._set_fn = set_fn

    @property
    def native_value(self) -> float | None:
        status = self.status
        if status is None:
            return None
        return status.temperatures.get(self._temp_key)

    @property
    def available(self) -> bool:
        status = self.status
        return super().available and status is not None and self._temp_key in status.temperatures

    async def async_set_native_value(self, value: float) -> None:
        await call_printops(self.coordinator, self._set_fn(self._printer_id, int(value)))


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PrintOpsConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up temperature target numbers per printer."""
    coordinator = entry.runtime_data
    client = coordinator.client

    def build(known: set) -> list[NumberEntity]:
        new: list[NumberEntity] = []
        for printer_id in coordinator.data.printers:
            status = coordinator.data.statuses.get(printer_id)
            descriptions = [
                ("nozzle_target_number", "nozzle_target", 0, 320,
                 lambda pid, v: client.async_set_nozzle_temperature(pid, v)),
            ]
            if status is not None and "nozzle_2_target" in status.temperatures:
                descriptions.append(
                    ("nozzle_2_target_number", "nozzle_2_target", 0, 320,
                     lambda pid, v: client.async_set_nozzle_temperature(pid, v, nozzle=1))
                )
            descriptions.extend([
                ("bed_target_number", "bed_target", 0, 140, lambda pid, v: client.async_set_bed_temperature(pid, v)),
            ])
            if status is not None and "chamber_target" in status.temperatures:
                descriptions.append(
                    ("chamber_target_number", "chamber_target", 0, 60, client.async_set_chamber_temperature)
                )
            for translation_key, temp_key, minimum, maximum, set_fn in descriptions:
                if (printer_id, translation_key) not in known:
                    known.add((printer_id, translation_key))
                    new.append(
                        PrintOpsTargetNumber(
                            coordinator, printer_id, translation_key, temp_key, minimum, maximum, set_fn
                        )
                    )
        return new

    setup_coordinator_entities(entry, async_add_entities, build)
