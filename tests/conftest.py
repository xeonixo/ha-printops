"""Shared fixtures and API payload mocks."""

from __future__ import annotations

import copy
import re

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.printops.const import CONF_API_KEY, CONF_URL, DOMAIN

BASE_URL = "http://printops.local:8080"
API = f"{BASE_URL}/api/v1"

PRINTERS_PAYLOAD = [
    {
        "id": 1,
        "name": "X1C",
        "serial_number": "00M09A3B2C00123",
        "model": "BL-P001",
        "firmware_version": "01.09.00.00",
        "nozzle_count": 1,
        "ip_address": "192.168.1.50",
    }
]

STATUS_PAYLOAD = {
    "id": 1,
    "name": "X1C",
    "connected": True,
    "state": "RUNNING",
    "progress": 42.5,
    "remaining_time": 87,
    "gcode_file": "benchy.3mf",
    "subtask_name": "Benchy plate 1",
    "temperatures": {
        "nozzle": 219.5,
        "nozzle_target": 220,
        "bed": 60.1,
        "bed_target": 60,
        "chamber": 38.0,
        "chamber_target": 45,
    },
    "wifi_signal": -52,
    "door_open": False,
    "chamber_light": True,
    "sdcard": True,
    "timelapse": False,
    "awaiting_plate_clear": False,
    "speed_level": 2,
    "cooling_fan_speed": 60,
    "big_fan1_speed": 40,
    "big_fan2_speed": 30,
    "heatbreak_fan_speed": 80,
    "active_extruder": 1,
    "tray_now": 4,
    "expected_tray": 5,
    "previous_tray": 4,
    "ams_filament_backup": True,
    "airduct_mode": "cooling",
    "ipcam": True,
    "wired_network": False,
    "next_pause": {"layer": 200, "minutes": 30},
    "queue_preheat": None,
    "control_connection": {
        "local_status_available": True,
        "local_control_available": True,
        "developer_lan": None,
        "cloud_configured": False,
        "active_control_path": "local",
    },
    "nozzles": [
        {"nozzle_type": "stainless_steel", "nozzle_diameter": "0.4"},
        {"nozzle_type": "stainless_steel", "nozzle_diameter": "0.4"},
    ],
    "current_plate_id": 1,
    "current_archive_id": 77,
    "current_run_id": 88,
    "printable_objects_count": 3,
    "hms_errors": [
        {
            "code": "0x4000",
            "attr": 2146834944,
            "module": 7,
            "severity": 1,
            "description": "Filament runout",
            "actions": [],
            "job_id": None,
            "full_code": "07FF020000004000",
        }
    ],
    "layer_num": 120,
    "total_layers": 280,
    "stg_cur_name": "Printing",
    "ams": [
        {
            "id": 1,
            "humidity": 12,
            "temp": 31.5,
            "dry_time": 45,
            "dry_status": 2,
            "dry_target_temp": 65,
            "is_ams_ht": False,
            "tray": [
                {
                    "id": 0,
                    "tray_type": "PLA",
                    "tray_color": "#FF0000",
                    "remain": 80,
                    "tray_sub_brands": "Bambu PLA Basic",
                    "tray_id_name": "A00-Y2",
                    "tray_info_idx": "GFA00",
                    "tag_uid": "04A1B2C3D4",
                    "tray_uuid": "a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6",
                    "state": 11,
                    "nozzle_temp_min": 190,
                    "nozzle_temp_max": 240,
                    "drying_temp": 55,
                    "drying_time": 12,
                },
                {"id": 1, "tray_type": None, "tray_color": None, "remain": 0},
            ],
        }
    ],
}

QUEUE_PAYLOAD = [
    {"id": 10, "printer_id": 1, "status": "printing"},
    {
        "id": 11,
        "printer_id": None,
        "status": "pending",
        "archive_name": "Benchy plate 2",
        "waiting_reason": "Waiting for a free printer",
    },
    {"id": 12, "printer_id": None, "status": "pending"},
    {"id": 13, "printer_id": 1, "status": "completed"},
]

STATUS_DISCONNECTED_PAYLOAD = {
    **copy.deepcopy(STATUS_PAYLOAD),
    "connected": False,
}

BASE_URL_2 = "http://printops2.local:8080"
API_2 = f"{BASE_URL_2}/api/v1"

PRINTERS_SECOND_PAYLOAD = [
    {
        "id": 1,
        "name": "P1S",
        "serial_number": "00M09A3B2C0999",
        "model": "BL-P003",
        "firmware_version": "01.09.00.00",
        "nozzle_count": 1,
    }
]

STATUS_SECOND_PAYLOAD = {
    **copy.deepcopy(STATUS_PAYLOAD),
    "name": "P1S",
    "ams": [],
}

PLUGS_PAYLOAD = [
    {
        "id": 5,
        "name": "Printer plug",
        "printer_id": 1,
        "last_state": "on",
        "plug_type": "tasmota",
        "controls_printer_power": True,
    },
    {
        "id": 6,
        "name": "MQTT plug",
        "printer_id": None,
        "last_state": "off",
        "plug_type": "mqtt",
        "controls_printer_power": False,
    },
]

PLUG_STATUS_PAYLOAD = {
    "state": "ON",
    "reachable": True,
    "device_name": "Sonoff S31",
    "energy": {"power": 123.5, "today": 1.25, "total": 42.0},
}

MAINTENANCE_PAYLOAD = [
    {
        "printer_id": 1,
        "printer_name": "X1C",
        "printer_model": "BL-P001",
        "total_print_hours": 100.5,
        "maintenance_items": [],
        "due_count": 1,
        "warning_count": 2,
    }
]

FIRMWARE_PAYLOAD = {
    "updates": [
        {
            "printer_id": 1,
            "printer_name": "X1C",
            "model": "BL-P001",
            "current_version": "01.09.00.00",
            "latest_version": "01.10.00.00",
            "update_available": True,
            "download_url": None,
            "release_notes": None,
            "available_versions": [],
        }
    ],
    "updates_available": 1,
}

ARCHIVE_STATS_PAYLOAD = {
    "total_prints": 42,
    "successful_prints": 40,
    "failed_prints": 2,
    "cancelled_prints": 1,
    "unconfirmed_prints": 3,
    "total_print_time_hours": 123.4,
    "total_filament_grams": 12500,
    "total_cost": 12.34,
    "prints_by_filament_type": {"PLA": 40},
    "prints_by_printer": {"1": 42},
    "total_energy_kwh": 98.7,
    "total_energy_cost": 30.5,
}

ENERGY_HISTORY_PAYLOAD = [
    {
        "bucket_start": "2026-12-23T00:00:00",
        "energy_kwh": 1.5,
        "energy_cost": 0.45,
        "source": "smart_plug_snapshots",
        "sample_count": 30,
    },
]

CAMERA_STATUS_PAYLOAD = {"active": True, "has_frames": True, "seconds_since_frame": 4.2, "stream_uptime": 120}
CAMERA_SNAPSHOT_BYTES = b"camera-snapshot-jpeg"
CAMERA_STREAM_BYTES = b"--frame\r\nContent-Type: image/jpeg\r\n\r\nframe-data\r\n--frame--\r\n"
CAMERA_STREAM_CONTENT_TYPE = "multipart/x-mixed-replace; boundary=frame"
LAST_PRINTS_PAYLOAD = [
    {
        "printer_id": 1,
        "archive_id": 77,
        "run_id": 88,
        "filename": "benchy.3mf",
        "print_name": "Benchy",
        "completed_at": "2026-12-22T18:30:00",
    }
]

HEALTH_PAYLOAD = {"status": "ok"}

COVER_BYTES = b"fake-cover-jpeg-bytes"

PRINTERS_DUAL_PAYLOAD = [
    *copy.deepcopy(PRINTERS_PAYLOAD),
    {
        "id": 2,
        "name": "X1E",
        "serial_number": "00M09A3B2C00456",
        "model": "BL-P002",
        "firmware_version": "01.09.00.00",
        "nozzle_count": 2,
    },
]

STATUS_DUAL_PAYLOAD = {
    **copy.deepcopy(STATUS_PAYLOAD),
    "id": 2,
    "name": "X1E",
    "temperatures": {
        **STATUS_PAYLOAD["temperatures"],
        "nozzle_2": 215.0,
        "nozzle_2_target": 220,
    },
    "ams": [],
    "vt_tray": [
        {
            "id": 0,
            "tray_type": "PETG",
            "tray_color": "#FFFFFF",
            "remain": 64,
            "tray_sub_brands": "Bambu PETG HF",
        }
    ],
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Load custom_components/printops in the test hass."""
    yield


@pytest.fixture(autouse=True)
def _threaded_resolver(monkeypatch):
    """Use ThreadedResolver in tests so pycares leaves no shutdown thread.

    Newer HA versions dropped the AsyncResolver import entirely — nothing to
    patch there.
    """
    import homeassistant.helpers.aiohttp_client as aiohttp_client
    from aiohttp.resolver import ThreadedResolver

    if hasattr(aiohttp_client, "AsyncResolver"):
        monkeypatch.setattr(aiohttp_client, "AsyncResolver", ThreadedResolver)


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="PrintOps (printops.local)",
        data={CONF_URL: BASE_URL, CONF_API_KEY: "bb_test"},
        unique_id="printops.local:8080",
    )


@pytest.fixture
def mock_config_entry_second() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="PrintOps (printops2.local)",
        data={CONF_URL: BASE_URL_2, CONF_API_KEY: "bb_test_2"},
        unique_id="printops2.local:8080",
    )


@pytest.fixture
def mock_api():
    """Mock all PrintOps endpoints used by the integration."""
    from aioresponses import aioresponses

    # Allow requests to HA's own aiohttp test server (127.0.0.1) through,
    # so tests can hit HA API endpoints while PrintOps routes stay mocked.
    with aioresponses(passthrough=["http://127.0.0.1"]) as mocked:

        def _register(
            status_payload=STATUS_PAYLOAD,
            printers_payload=PRINTERS_PAYLOAD,
            queue_payload=QUEUE_PAYLOAD,
            plugs_payload=PLUGS_PAYLOAD,
            status_payloads=None,
            cover_status=200,
            base_url=BASE_URL,
        ) -> None:
            api = base_url.rstrip("/") + "/api/v1"
            # The WebSocket token is rejected by default, so tests exercise the
            # polling path; the WebSocket itself is covered by a real test server.
            mocked.post(f"{api}/auth/ws-token", status=403, payload={"detail": "forbidden"})
            mocked.get(f"{api}/system/health", payload=HEALTH_PAYLOAD)
            mocked.get(f"{api}/printers/", payload=printers_payload)
            for printer in printers_payload:
                pid = printer["id"]
                mocked.get(
                    f"{api}/printers/{pid}/status",
                    payload=(status_payloads or {}).get(pid, status_payload),
                )
                mocked.get(
                    f"{api}/printers/{pid}/cover",
                    status=cover_status,
                    body=COVER_BYTES if cover_status == 200 else b"",
                    content_type="image/jpeg",
                )
                mocked.post(f"{api}/printers/{pid}/print/pause", payload={"success": True})
                mocked.post(f"{api}/printers/{pid}/print/resume", payload={"success": True})
                mocked.post(f"{api}/printers/{pid}/print/stop", payload={"success": True})
                mocked.post(f"{api}/printers/{pid}/chamber-light?on=true", payload={"success": True})
                mocked.post(f"{api}/printers/{pid}/chamber-light?on=false", payload={"success": True})
                for mode in (1, 2, 3, 4):
                    mocked.post(f"{api}/printers/{pid}/print-speed?mode={mode}", payload={"success": True})
            for item in queue_payload:
                mocked.post(
                    f"{api}/queue/{item['id']}/start?skip_filament_check=true",
                    payload={"success": True},
                )
                mocked.post(
                    f"{api}/queue/{item['id']}/start?skip_filament_check=false",
                    payload={"success": True},
                )
                mocked.post(f"{api}/queue/{item['id']}/cancel", payload={"success": True})
            mocked.get(f"{api}/queue/", payload=queue_payload)
            mocked.get(f"{api}/smart-plugs/", payload=plugs_payload)
            for plug in plugs_payload:
                mocked.get(f"{api}/smart-plugs/{plug['id']}/status", payload=PLUG_STATUS_PAYLOAD)
                mocked.post(f"{api}/smart-plugs/{plug['id']}/control", payload={"success": True})
            for printer in printers_payload:
                pid = printer["id"]
                mocked.post(f"{api}/printers/{pid}/clear-plate", payload={"success": True})
                for ams_id in (1,):
                    mocked.post(
                        f"{api}/printers/{pid}/drying/start"
                        f"?ams_id={ams_id}&temp=55&duration=6&filament=&rotate_tray=false",
                        payload={"status": "drying_started"},
                    )
                    mocked.post(
                        f"{api}/printers/{pid}/drying/stop?ams_id={ams_id}",
                        payload={"status": "drying_stopped"},
                    )
                    mocked.post(
                        f"{api}/printers/{pid}/ams/unload-all?ams_id={ams_id}",
                        payload={"success": True},
                    )
            mocked.get(f"{api}/maintenance/overview", payload=MAINTENANCE_PAYLOAD)
            mocked.get(f"{api}/firmware/updates", payload=FIRMWARE_PAYLOAD)
            mocked.get(f"{api}/archives/stats", payload=ARCHIVE_STATS_PAYLOAD)
            mocked.get(
                re.compile(rf"{re.escape(api)}/archives/energy-history.*"),
                payload=ENERGY_HISTORY_PAYLOAD,
            )
            mocked.get(f"{api}/archives/last-per-printer", payload=LAST_PRINTS_PAYLOAD)
            for printer in printers_payload:
                pid = printer["id"]
                mocked.get(f"{api}/printers/{pid}/camera/status", payload=CAMERA_STATUS_PAYLOAD)
                mocked.get(
                    f"{api}/printers/{pid}/camera/snapshot",
                    body=CAMERA_SNAPSHOT_BYTES,
                    content_type="image/jpeg",
                )
                mocked.get(
                    re.compile(rf"{re.escape(api)}/printers/{pid}/camera/stream.*"),
                    body=CAMERA_STREAM_BYTES,
                    content_type=CAMERA_STREAM_CONTENT_TYPE,
                )

        yield _register
