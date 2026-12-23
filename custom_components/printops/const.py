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

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.CAMERA,
    Platform.EVENT,
    Platform.FAN,
    Platform.IMAGE,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.UPDATE,
]

SERVICE_PAUSE_PRINT = "pause_print"
SERVICE_RESUME_PRINT = "resume_print"
SERVICE_STOP_PRINT = "stop_print"
SERVICE_SET_CHAMBER_LIGHT = "set_chamber_light"
SERVICE_SET_PRINT_SPEED = "set_print_speed"
SERVICE_START_QUEUE_ITEM = "start_queue_item"
SERVICE_CANCEL_QUEUE_ITEM = "cancel_queue_item"
SERVICE_CLEAR_PLATE = "clear_plate"
SERVICE_START_DRYING = "start_drying"
SERVICE_STOP_DRYING = "stop_drying"
SERVICE_AMS_LOAD = "ams_load"
SERVICE_AMS_UNLOAD = "ams_unload"
SERVICE_AMS_UNLOAD_ALL = "ams_unload_all"
SERVICE_SKIP_OBJECTS = "skip_objects"

ATTR_ITEM_ID = "item_id"
ATTR_ON = "state"
ATTR_MODE = "mode"
ATTR_SKIP_FILAMENT_CHECK = "skip_filament_check"
ATTR_TEMP = "temp"
ATTR_DURATION = "duration"
ATTR_TRAY_ID = "tray_id"
ATTR_OBJECT_IDS = "object_ids"
ATTR_ROTATE_TRAY = "rotate_tray"

DRYING_MIN_TEMP = 45
DRYING_MAX_TEMP = 85
DRYING_MIN_DURATION = 1
DRYING_MAX_DURATION = 24


class PrinterState(StrEnum):
    """Normalized printer states reported by PrintOps."""

    IDLE = "IDLE"
    RUNNING = "RUNNING"
    PAUSE = "PAUSE"
    FINISH = "FINISH"
    FAILED = "FAILED"
    PREPARE = "PREPARE"
    SLICING = "SLICING"
