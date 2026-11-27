"""Constants for the PrintOps integration."""

from enum import StrEnum

from homeassistant.const import Platform

DOMAIN = "printops"

CONF_URL = "url"
CONF_API_KEY = "api_key"
CONF_SCAN_INTERVAL = "scan_interval"

DEFAULT_SCAN_INTERVAL = 30
MIN_SCAN_INTERVAL = 10
MAX_SCAN_INTERVAL = 300

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]


class PrinterState(StrEnum):
    """Normalized printer states reported by PrintOps."""

    IDLE = "IDLE"
    RUNNING = "RUNNING"
    PAUSE = "PAUSE"
    FINISH = "FINISH"
    FAILED = "FAILED"
    PREPARE = "PREPARE"
    SLICING = "SLICING"
