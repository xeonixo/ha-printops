"""Controllable fan entities (part, auxiliary, chamber)."""

from __future__ import annotations

from homeassistant.components.fan import FanEntity, FanEntityFeature
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import PrintOpsConfigEntry
from .api import PrintOpsAuthError, PrintOpsError
from .coordinator import PrintOpsDataUpdateCoordinator
from .entity import PrintOpsPrinterEntity


class PrintOpsFan(PrintOpsPrinterEntity, FanEntity):
    """A printer fan with percentage control."""

    _attr_supported_features = FanEntityFeature.SET_SPEED

    def __init__(
        self,
        coordinator: PrintOpsDataUpdateCoordinator,
        printer_id: int,
        translation_key: str,
        fan_param: str,
        speed_key: str,
    ) -> None:
        super().__init__(coordinator, printer_id)
        self._attr_translation_key = translation_key
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{printer_id}_{translation_key}"
        self._fan_param = fan_param
        self._speed_key = speed_key

    @property
    def percentage(self) -> int | None:
        status = self.status
        if status is None:
            return None
        return getattr(status, self._speed_key)

    @property
    def is_on(self) -> bool | None:
        percentage = self.percentage
        if percentage is None:
            return None
        return percentage > 0

    async def async_set_percentage(self, percentage: int) -> None:
        try:
            await self.coordinator.client.async_set_fan_speed(self._printer_id, self._fan_param, percentage)
        except PrintOpsAuthError as err:
            raise HomeAssistantError(f"PrintOps rejected the API key: {err}") from err
        except PrintOpsError as err:
            raise HomeAssistantError(str(err)) from err
        await self.coordinator.async_request_refresh()


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PrintOpsConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up fan entities per printer."""
    coordinator = entry.runtime_data
    known: set[tuple[int, str]] = set()

    @callback
    def _async_add() -> None:
        new: list[FanEntity] = []
        for printer_id in coordinator.data.printers:
            status = coordinator.data.statuses.get(printer_id)
            fans = [
                ("part_fan", "part", "cooling_fan_speed"),
                ("auxiliary_fan", "aux", "big_fan1_speed"),
                ("chamber_fan", "chamber", "big_fan2_speed"),
            ]
            # The second auxiliary fan only exists on printers with airduct part 10.
            if status is not None and status.left_aux_fan_speed is not None:
                fans.append(("auxiliary_fan_2", "aux2", "left_aux_fan_speed"))
            for translation_key, fan_param, speed_key in fans:
                if (printer_id, translation_key) not in known:
                    known.add((printer_id, translation_key))
                    new.append(
                        PrintOpsFan(coordinator, printer_id, translation_key, fan_param, speed_key)
                    )
        if new:
            async_add_entities(new)

    _async_add()
    entry.async_on_unload(coordinator.async_add_listener(_async_add))
