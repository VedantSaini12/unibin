"""
arduino_client.py
-----------------
Client module for communicating with Arduino-based smart bins over the network.
Replaces esp32_client.py with an Arduino-compatible approach.
Also fetches live fill levels from the server API (ultrasonic sensor data).

The Arduino (with Ethernet/WiFi shield) or a PC-side bridge exposes a simple
HTTP REST API.  This module polls those endpoints and falls back to mock data
when the hardware is not reachable.

Supported architectures:
  1. Arduino with Ethernet/WiFi shield serving HTTP directly
  2. PC-side bridge (Flask/FastAPI) that proxies serial ↔ HTTP
  3. Offline / demo mode → returns mock data automatically

Configuration:
  Set ARDUINO_BRIDGE_URL to the base URL of whichever server is running.
  When the URL is empty or the server is unreachable, mock data is used.

Typical endpoints the bridge/Arduino should expose:
    GET  <base>/api/bins              → list of all bin status dicts
    GET  <base>/api/bins/<bin_id>     → single bin status dict
    POST <base>/api/bins/<bin_id>/command  → send command (empty, lock, etc.)
    GET  <base>/api/current_bin       → latest classifier output (int)
"""

from __future__ import annotations

import logging
import os

try:
    import requests
except ImportError:
    requests = None  # type: ignore[assignment]

from mock_data import MOCK_BINS

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
# Set via environment variable or edit directly.
# Examples:
#   "http://192.168.1.50"          → Arduino with Ethernet shield
#   "http://localhost:5000"        → PC-side bridge (Flask/FastAPI)
#   ""                             → offline / mock-data mode
ARDUINO_BRIDGE_URL: str = os.environ.get("ARDUINO_BRIDGE_URL", "")

# URL for the local mailbox server that receives fill data from bridge.py
FILL_SERVER_URL: str = os.environ.get("FILL_SERVER_URL", "http://localhost:5000")

# How long to wait for a response before falling back to mock data
TIMEOUT_SECONDS: float = float(os.environ.get("ARDUINO_TIMEOUT", "3"))

# Set to True to always use mock data regardless of ARDUINO_BRIDGE_URL
FORCE_MOCK: bool = os.environ.get("ARDUINO_FORCE_MOCK", "").lower() in (
    "1",
    "true",
    "yes",
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _base_url() -> str | None:
    """Return the configured base URL, stripped of trailing slashes, or None."""
    if FORCE_MOCK or not ARDUINO_BRIDGE_URL:
        return None
    return ARDUINO_BRIDGE_URL.rstrip("/")


def _get_json(path: str) -> dict | list | None:
    """Perform a GET request and return parsed JSON, or None on failure."""
    base = _base_url()
    if base is None:
        return None
    if requests is None:
        logger.warning("'requests' package not installed — using mock data")
        return None
    url = f"{base}{path}"
    try:
        resp = requests.get(url, timeout=TIMEOUT_SECONDS)
        resp.raise_for_status()
        return resp.json()
    except requests.ConnectionError:
        logger.debug("Arduino/bridge not reachable at %s — using mock data", url)
        return None
    except requests.Timeout:
        logger.debug("Arduino/bridge timed out at %s — using mock data", url)
        return None
    except requests.RequestException as exc:
        logger.warning("Arduino/bridge request failed: %s — using mock data", exc)
        return None
    except ValueError:
        logger.warning(
            "Arduino/bridge returned non-JSON from %s — using mock data", url
        )
        return None


def _post_json(path: str, payload: dict | None = None) -> dict | None:
    """Perform a POST request and return parsed JSON, or None on failure."""
    base = _base_url()
    if base is None:
        return None
    if requests is None:
        return None
    url = f"{base}{path}"
    try:
        resp = requests.post(url, json=payload or {}, timeout=TIMEOUT_SECONDS)
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException as exc:
        logger.warning("Arduino/bridge POST failed: %s", exc)
        return None
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Public API  (same interface as esp32_client.py)
# ---------------------------------------------------------------------------


def fetch_all_bins() -> list[dict]:
    """Return a list of all bin data dicts.

    Tries the Arduino bridge first; falls back to MOCK_BINS when offline.
    The returned structure matches what the UI and compartments.py expect:
        [
            {
                "id": "BIN-001",
                "name": "Main Entrance Bin",
                "location": "...",
                "status": "online",
                "compartments": [
                    {"type": "General Waste", "icon": "🗑️", "fill_level": 72},
                    ...
                ],
                "sorting_log": [...],
                "emptying_log": [...],
                ...
            },
            ...
        ]
    """
    data = _get_json("/api/bins")
    if isinstance(data, list) and len(data) > 0:
        logger.info("Fetched %d bin(s) from Arduino bridge", len(data))
        return data

    # Fallback — use mock data, then patch in live fill levels
    logger.debug("Using mock bin data (%d bins)", len(MOCK_BINS))
    import copy

    bins = copy.deepcopy(MOCK_BINS)
    _patch_fill_levels(bins)
    return bins


def fetch_bin_data(bin_id: str) -> dict | None:
    """Return data for a single bin by its ID.

    Tries the Arduino bridge endpoint, then falls back to searching
    MOCK_BINS locally.
    """
    data = _get_json(f"/api/bins/{bin_id}")
    if isinstance(data, dict) and data.get("id"):
        return data

    # Fallback — search mock data
    for b in MOCK_BINS:
        if b["id"] == bin_id:
            return b
    return None


def send_command(bin_id: str, command: str) -> dict:
    """Send a command to an Arduino-controlled bin (e.g. 'empty', 'lock').

    Tries the bridge; returns a mock acknowledgement if unreachable.
    """
    result = _post_json(f"/api/bins/{bin_id}/command", {"command": command})
    if result is not None:
        return result

    # Mock acknowledgement
    return {
        "success": True,
        "bin_id": bin_id,
        "command": command,
        "message": f"Command '{command}' acknowledged (mock — Arduino offline).",
    }


def fetch_fill_levels() -> dict | None:
    """Fetch live fill levels from the local server API.

    Returns a dict like {0: 0.0, 1: 0.0, 2: 0.0, 3: 45.7, "_version": 5}
    or None on failure.  The "_version" key is an integer that increments
    every time bridge.py POSTs new sensor data.
    """
    if requests is None:
        return None
    url = FILL_SERVER_URL.rstrip("/") + "/api/fill"
    try:
        resp = requests.get(url, timeout=2)
        resp.raise_for_status()
        data = resp.json()
        fill = data.get("fill", {})
        result = {int(k): float(v) for k, v in fill.items()}
        result["_version"] = int(data.get("version", 0))
        return result
    except requests.ConnectionError:
        logger.debug("Fill server not reachable at %s", url)
        return None
    except Exception as exc:
        logger.debug("Fill level fetch failed: %s", exc)
        return None


def _patch_fill_levels(bins: list[dict]) -> None:
    """Patch live fill levels into bin compartment data.

    Only Recyclable (index 3) has a real sensor right now.
    All others are set to 0.
    If the server is unreachable, all fill levels are zeroed out
    so we never show stale/pre-coded values.
    """
    levels = fetch_fill_levels()
    if levels is None:
        # No server running — zero everything out
        for b in bins:
            for comp in b.get("compartments", []):
                comp["fill_level"] = 0.0
        return

    for b in bins:
        for i, comp in enumerate(b.get("compartments", [])):
            comp["fill_level"] = round(levels.get(i, 0.0), 1)


def fetch_current_bin() -> int:
    """Fetch the latest classifier output from the bridge.

    Returns 0 (uncertain) if the bridge is unreachable.
    This is an extra endpoint not in esp32_client — useful if the
    Arduino or bridge is also receiving the classifier stream and
    you want the UI to show what the Arduino is currently acting on.
    """
    data = _get_json("/api/current_bin")
    if isinstance(data, dict):
        return int(data.get("bin", 0))
    if isinstance(data, (int, float)):
        return int(data)
    return 0


def is_online() -> bool:
    """Quick connectivity check — True if the bridge responds."""
    base = _base_url()
    if base is None:
        return False
    if requests is None:
        return False
    try:
        resp = requests.get(f"{base}/api/bins", timeout=min(TIMEOUT_SECONDS, 2))
        return resp.ok
    except requests.RequestException:
        return False
