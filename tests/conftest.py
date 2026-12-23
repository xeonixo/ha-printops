"""Shared fixtures and API payload mocks."""

from __future__ import annotations

import copy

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
    },
    "wifi_signal": -52,
    "door_open": False,
    "chamber_light": True,
    "sdcard": True,
    "timelapse": False,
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
            "is_ams_ht": False,
            "tray": [
                {
                    "id": 0,
                    "tray_type": "PLA",
                    "tray_color": "#FF0000",
                    "remain": 80,
                    "tray_sub_brands": "Bambu PLA Basic",
                },
                {"id": 1, "tray_type": None, "tray_color": None, "remain": 0},
            ],
        }
    ],
}

QUEUE_PAYLOAD = [
    {"id": 10, "printer_id": 1, "status": "printing"},
    {"id": 11, "printer_id": None, "status": "pending"},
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
    {"id": 5, "name": "Printer plug", "printer_id": 1, "last_state": "on"},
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

    with aioresponses() as mocked:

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

        yield _register
