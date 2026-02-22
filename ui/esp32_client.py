"""
esp32_client.py
---------------
Template module for communicating with ESP32 microcontrollers in each smart bin.
All functions currently return mock data.  Replace the placeholders with real
HTTP / MQTT calls once the hardware endpoints are available.

Typical ESP32 REST API pattern:
    GET  http://<esp32-ip>/api/bin          → returns bin status JSON
    POST http://<esp32-ip>/api/bin/empty    → triggers the empty routine
"""

import requests
from mock_data import MOCK_BINS

# ---------------------------------------------------------------------------
# Configuration — update these when real hardware is connected
# ---------------------------------------------------------------------------
# TODO: Replace with a mapping of bin IDs → ESP32 IP addresses or hostnames
ESP32_ENDPOINTS: dict[str, str] = {
    # "BIN-001": "http://192.168.1.101",
    # "BIN-002": "http://192.168.1.102",
    # "BIN-003": "http://192.168.1.103",
}

TIMEOUT_SECONDS = 5


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def fetch_all_bins() -> list[dict]:
    """Return a list of all bin data dicts.

    TODO: iterate over ESP32_ENDPOINTS, call each one, and aggregate results.
    Example real implementation:
        bins = []
        for bin_id, url in ESP32_ENDPOINTS.items():
            try:
                resp = requests.get(f"{url}/api/bin", timeout=TIMEOUT_SECONDS)
                resp.raise_for_status()
                bins.append(resp.json())
            except requests.RequestException as exc:
                bins.append({"id": bin_id, "status": "offline", "error": str(exc)})
        return bins
    """
    return MOCK_BINS


def fetch_bin_data(bin_id: str) -> dict | None:
    """Return data for a single bin by its ID.

    TODO: call the specific ESP32 endpoint for this bin.
    Example real implementation:
        url = ESP32_ENDPOINTS.get(bin_id)
        if url is None:
            return None
        resp = requests.get(f"{url}/api/bin", timeout=TIMEOUT_SECONDS)
        resp.raise_for_status()
        return resp.json()
    """
    for b in MOCK_BINS:
        if b["id"] == bin_id:
            return b
    return None


def send_command(bin_id: str, command: str) -> dict:
    """Send a command to a bin's ESP32 (e.g. 'empty', 'lock', 'unlock').

    TODO: POST to the ESP32 endpoint.
    Example real implementation:
        url = ESP32_ENDPOINTS.get(bin_id)
        if url is None:
            return {"success": False, "error": "Unknown bin"}
        resp = requests.post(f"{url}/api/bin/{command}", timeout=TIMEOUT_SECONDS)
        resp.raise_for_status()
        return resp.json()
    """
    return {
        "success": True,
        "bin_id": bin_id,
        "command": command,
        "message": f"Command '{command}' acknowledged (mock).",
    }
