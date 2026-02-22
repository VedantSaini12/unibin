"""
bridge.py — Polls the local API and sends the bin integer to Arduino over USB serial.
           Also reads ultrasonic fill percentage from Arduino and POSTs to /api/fill.

Usage:
    python bridge.py
    python bridge.py --port COM3
    python bridge.py --port COM3 --api http://localhost:5000
    python bridge.py --list

The Arduino receives a single byte (0-4):
    0 = idle / no detection
    1 = Paper/card
    2 = Organic/Food Waste
    3 = Glass
    4 = Recyclable

The Arduino sends back lines like:
    FILL:45.7
    (ultrasonic distance converted to fill percentage for Recyclable compartment)
"""

import argparse
import time

import requests
import serial
import serial.tools.list_ports

DEFAULT_API = "http://localhost:5000"
DEFAULT_BAUD = 9600
POLL_INTERVAL = 1.5
RECYCLABLE_COMPARTMENT = 3  # index of the Recyclable compartment


def find_arduino():
    """Auto-detect Arduino serial port."""
    for p in serial.tools.list_ports.comports():
        desc = (p.description or "").lower()
        mfg = (p.manufacturer or "").lower()
        combined = f"{desc} {mfg}"
        if any(
            kw in combined
            for kw in (
                "arduino",
                "ch340",
                "cp210",
                "ftdi",
                "usb-serial",
                "genuino",
                "usb serial",
            )
        ):
            return p.device
    # fallback: return the first available port
    ports = list(serial.tools.list_ports.comports())
    if ports:
        return ports[0].device
    return None


def list_ports():
    """Print all available serial ports."""
    ports = list(serial.tools.list_ports.comports())
    if not ports:
        print("No serial ports found. Plug in the Arduino!")
        return
    for p in ports:
        print(f"  {p.device:10s} {p.description} [{p.manufacturer or '?'}]")


def main():
    parser = argparse.ArgumentParser(
        description="Polls API and sends bin number to Arduino over USB serial."
    )
    parser.add_argument(
        "--port",
        type=str,
        default=None,
        help="Serial port (e.g. COM3). Auto-detects if not set.",
    )
    parser.add_argument(
        "--baud",
        type=int,
        default=DEFAULT_BAUD,
        help=f"Baud rate (default: {DEFAULT_BAUD})",
    )
    parser.add_argument(
        "--api",
        type=str,
        default=DEFAULT_API,
        help=f"API server URL (default: {DEFAULT_API})",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=POLL_INTERVAL,
        help=f"Poll interval in seconds (default: {POLL_INTERVAL})",
    )
    parser.add_argument(
        "--list", action="store_true", help="List available serial ports and exit."
    )
    args = parser.parse_args()

    if args.list:
        list_ports()
        return

    # Find Arduino
    port = args.port or find_arduino()
    if not port:
        print("ERROR: No Arduino found.")
        list_ports()
        return

    # Open serial
    print(f"[bridge] Connecting to Arduino on {port} at {args.baud} baud...")
    try:
        ser = serial.Serial(port, args.baud, timeout=1)
        time.sleep(2)  # Arduino resets on serial open
    except serial.SerialException as e:
        print(f"ERROR: Cannot open {port}: {e}")
        return

    # Read any boot messages from Arduino
    while ser.in_waiting > 0:
        line = ser.readline().decode("utf-8", errors="replace").strip()
        if line:
            print(f"[arduino] {line}")

    api_url = args.api.rstrip("/") + "/api/bin"
    print(f"[bridge] Connected! Polling {api_url} every {args.interval}s")
    print(f"[bridge] Press Ctrl+C to stop.\n")

    last_sent = -1

    try:
        while True:
            # Poll API
            try:
                resp = requests.get(api_url, timeout=3)
                resp.raise_for_status()
                bin_num = int(resp.json().get("bin", 0))
            except requests.ConnectionError:
                print(f"[bridge] Cannot reach {api_url} — is server.py running?")
                time.sleep(args.interval)
                continue
            except Exception as e:
                print(f"[bridge] API error: {e}")
                time.sleep(args.interval)
                continue

            # Send to Arduino if changed
            if bin_num != last_sent:
                bin_num = max(0, min(255, bin_num))
                ser.write(bytes([bin_num]))
                ser.flush()
                names = {
                    0: "Idle",
                    1: "Paper/card",
                    2: "Organic/Food Waste",
                    3: "Glass",
                    4: "Recyclable",
                }
                print(f"[bridge] → Arduino: {bin_num} ({names.get(bin_num, '?')})")
                last_sent = bin_num

            # Read any response from Arduino
            while ser.in_waiting > 0:
                line = ser.readline().decode("utf-8", errors="replace").strip()
                if not line:
                    continue

                # Check for fill level data: "FILL:45.7"
                if line.startswith("FILL:"):
                    try:
                        raw_pct = float(line.split(":", 1)[1])
                        pct = round(max(0.0, min(100.0, raw_pct)), 1)
                        print(f"[bridge] ← Arduino: Recyclable fill = {pct}%")
                        # POST to server
                        try:
                            fill_url = args.api.rstrip("/") + "/api/fill"
                            requests.post(
                                fill_url,
                                json={
                                    "compartment": RECYCLABLE_COMPARTMENT,
                                    "percent": pct,
                                },
                                timeout=3,
                            )
                        except Exception as e:
                            print(f"[bridge] Fill POST error: {e}")
                    except ValueError:
                        print(f"[bridge] ← Arduino (bad FILL): {line}")
                else:
                    print(f"[bridge] ← Arduino: {line}")

            time.sleep(args.interval)

    except KeyboardInterrupt:
        print("\n[bridge] Stopping...")
        try:
            ser.write(bytes([0]))
            ser.flush()
        except Exception:
            pass
    finally:
        ser.close()
        print("[bridge] Done.")


if __name__ == "__main__":
    main()
