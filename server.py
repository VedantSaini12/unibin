"""
server.py
=========
Lightweight Flask server that acts as a one-shot mailbox between
camera.py (producer) and any consumer.



Endpoints:
    POST /api/bin          — camera.py sets the current bin
        Body: {"bin": 3}   (or just the raw integer as text)
        Response: {"status": "ok", "bin": 3}

    GET  /api/bin          — fetch the current bin (and clear it)
        Response: {"bin": 3}   (or {"bin": 0} if nothing pending)

    GET  /api/bin?peek=1   — read without clearing (for debugging)
        Response: {"bin": 3}

    GET  /api/status       — health check / debug info
        Response: {"online": true, "current_bin": 0, "total_posts": 12, ...}

Usage:
    python server.py
    python server.py --port 5000
    python server.py --host 0.0.0.0 --port 5000

"""

from __future__ import annotations

import argparse
import threading
import time

from flask import Flask, jsonify, request

app = Flask(__name__)

# ── Shared state (thread-safe) ──────────────────────────────────────────────
_lock = threading.Lock()
_current_bin: int = 0
_last_post_time: float = 0.0
_total_posts: int = 0
_total_gets: int = 0

# ── Fill levels (from ultrasonic sensor via bridge.py) ──────────────────────
# Compartments: 0=Paper/card, 1=Organic/Food Waste, 2=Glass, 3=Recyclable
# Only Recyclable (index 3) has a real sensor right now; others stay at 0.
_fill_levels: dict[int, float] = {0: 0.0, 1: 0.0, 2: 0.0, 3: 0.0}
_fill_version: int = 0
_fill_names: dict[int, str] = {
    0: "Paper/card",
    1: "Organic/Food Waste",
    2: "Glass",
    3: "Recyclable",
}


# ── Fill level endpoints ────────────────────────────────────────────────────


@app.route("/api/fill", methods=["GET"])
def get_fill():
    """Return fill levels for all compartments.

    Response: {"fill": {"0": 0.0, "1": 0.0, "2": 0.0, "3": 45.7}, "names": {...}}
    """
    with _lock:
        return jsonify(
            {
                "fill": {str(k): v for k, v in _fill_levels.items()},
                "names": {str(k): v for k, v in _fill_names.items()},
                "version": _fill_version,
            }
        )


@app.route("/api/fill", methods=["POST"])
def post_fill():
    """Set the fill level for a compartment (from Arduino via bridge.py).

    Body: {"compartment": 3, "percent": 45.7}
    """
    data = request.get_json(silent=True)
    if not data or "compartment" not in data or "percent" not in data:
        return jsonify({"error": 'Need {"compartment": int, "percent": float}'}), 400

    try:
        comp = int(data["compartment"])
        pct = float(data["percent"])
    except (ValueError, TypeError):
        return jsonify({"error": "compartment must be int, percent must be float"}), 400

    global _fill_version

    pct = round(max(0.0, min(100.0, pct)), 1)

    with _lock:
        _fill_levels[comp] = pct
        _fill_version += 1

    name = _fill_names.get(comp, f"Compartment {comp}")
    print(f"[server] Fill level: {name} = {pct}%")
    return jsonify({"status": "ok", "compartment": comp, "percent": pct})


# ── Bin endpoints ───────────────────────────────────────────────────────────


@app.route("/api/bin", methods=["GET"])
def get_bin():
    """Returns the pending bin and clears it.

    Query params:
        peek=1  — return the value WITHOUT clearing (for debugging)
    """
    global _current_bin, _total_gets

    peek = request.args.get("peek", "0") in ("1", "true", "yes")

    with _lock:
        value = _current_bin
        _total_gets += 1
        if not peek and _current_bin != 0:
            _current_bin = 0  # auto-clear after fetch

    return jsonify({"bin": value})


@app.route("/api/bin", methods=["POST"])
def post_bin():
    """Sets the pending bin number.

    Accepts JSON: {"bin": 3}
    Or plain text body: 3
    """
    global _current_bin, _last_post_time, _total_posts

    bin_value = None

    # Try JSON first
    data = request.get_json(silent=True)
    if data and "bin" in data:
        try:
            bin_value = int(data["bin"])
        except (ValueError, TypeError):
            return jsonify({"error": "bin must be an integer"}), 400

    # Fall back to plain text body
    if bin_value is None:
        try:
            bin_value = int(request.get_data(as_text=True).strip())
        except (ValueError, TypeError):
            return jsonify(
                {"error": "Could not parse bin number from request body"}
            ), 400

    # Validate range
    if bin_value < 0 or bin_value > 255:
        return jsonify({"error": f"bin must be 0–255, got {bin_value}"}), 400

    with _lock:
        _current_bin = bin_value
        _last_post_time = time.time()
        _total_posts += 1

    print(f"[server] Bin set to {bin_value}")
    return jsonify({"status": "ok", "bin": bin_value})


@app.route("/api/status", methods=["GET"])
def status():
    """Health check and debug info."""
    with _lock:
        return jsonify(
            {
                "online": True,
                "current_bin": _current_bin,
                "total_posts": _total_posts,
                "total_gets": _total_gets,
                "last_post_time": _last_post_time,
                "seconds_since_last_post": (
                    round(time.time() - _last_post_time, 1)
                    if _last_post_time > 0
                    else None
                ),
            }
        )


@app.route("/", methods=["GET"])
def index():
    """Simple landing page so you know the server is running."""
    with _lock:
        current = _current_bin
        posts = _total_posts
        gets = _total_gets

    return (
        f"""
    <html>
    <head><title>UniBin Server</title></head>
    <body style="font-family:monospace; background:#1a1a2e; color:#e6f1ff; padding:2rem;">
        <h1>♻️ UniBin Server</h1>
        <p>One-shot mailbox server</p>
        <hr style="border-color:#333;">
        <p><strong>Current bin:</strong> {current}</p>
        <p><strong>Total POSTs:</strong> {posts}</p>
        <p><strong>Total GETs:</strong> {gets}</p>
        <hr style="border-color:#333;">
        <h3>Endpoints</h3>
        <ul>
            <li><code>GET  /api/bin</code> — fetch bin (auto-clears)</li>
            <li><code>GET  /api/bin?peek=1</code> — fetch bin (no clear)</li>
            <li><code>POST /api/bin</code> — set bin (JSON or plain text)</li>
            <li><code>GET  /api/status</code> — health check</li>
        </ul>
        <h3>Test</h3>
        <p>Set bin: <code>curl -X POST http://localhost:5000/api/bin -H "Content-Type: application/json" -d '{{"bin": 3}}'</code></p>
        <p>Get bin: <code>curl http://localhost:5000/api/bin</code></p>
    </body>
    </html>
    """,
        200,
        {"Content-Type": "text/html"},
    )


# ── CLI ─────────────────────────────────────────────────────────────────────


def main():
    parser = argparse.ArgumentParser(
        description="UniBin mailbox server.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    python server.py
    python server.py --port 5000
    python server.py --host 0.0.0.0 --port 5000

Then:
    # Set a bin value:
    curl -X POST http://localhost:5000/api/bin -H "Content-Type: application/json" -d '{"bin": 3}'

    # Fetch (and auto-clear):
    curl http://localhost:5000/api/bin
    # -> {"bin": 3}

    curl http://localhost:5000/api/bin
    # -> {"bin": 0}   (already cleared)
        """,
    )
    parser.add_argument(
        "--host",
        type=str,
        default="0.0.0.0",
        help="Host to bind to (default: 0.0.0.0 — all interfaces)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=5000,
        help="Port to listen on (default: 5000)",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable Flask debug mode (auto-reload on code changes)",
    )
    args = parser.parse_args()

    print(f"[server] Starting UniBin mailbox server on {args.host}:{args.port}")
    print(f"[server] POST to: http://localhost:{args.port}/api/bin")
    print(f"[server] GET from: http://localhost:{args.port}/api/bin")

    app.run(host=args.host, port=args.port, debug=args.debug)


if __name__ == "__main__":
    main()
