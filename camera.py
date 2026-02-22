"""
Smart Sorting Bin — Camera Controller
=======================================
Continuously classifies whatever is in front of the camera.
Outputs a bin number to stdout every classification cycle for Arduino:
    0 = uncertain / no confident match
    1 = Paper
    2 = Food Waste
    3 = General Waste
    4 = Plastic

All status messages go to stderr so stdout is a clean integer stream.
Arduino just reads the latest line and acts on it.

Supports local webcams AND phone cameras over the network via IP Webcam
(Android) or IPCam (iOS).  Pass a stream URL with --url.

Usage:
    python camera.py
    python camera.py --camera 1
    python camera.py --url http://192.168.1.42:8080/video
    python camera.py --url http://192.168.1.42:4747/video
    python camera.py --no-display
    python camera.py --confidence 0.4
    python camera.py --no-display | your_arduino_bridge.py

Phone camera setup:
    1. Install "IP Webcam" (Android) or "IPCam" (iOS) on your phone
    2. Start the server in the app — it will show a URL like
       http://192.168.1.42:8080
    3. Pass the video stream URL to this script:
       python camera.py --url http://192.168.1.42:8080/video
    4. Make sure your phone and PC are on the same Wi-Fi network

Common stream URL patterns:
    IP Webcam (Android):   http://<phone-ip>:8080/video
    DroidCam (Android):    http://<phone-ip>:4747/video
    IPCam (iOS):           http://<phone-ip>:<port>/video

Keys (when display is on):
    q / ESC  — quit
    s        — save screenshot
"""

from __future__ import annotations

import argparse
import os
import sys
import threading
import time
from datetime import datetime

import cv2
import requests

from classifier import WasteClassifier
from config import (
    CAMERA_FPS,
    CAMERA_HEIGHT,
    CAMERA_INDEX,
    CAMERA_WIDTH,
    CONFIDENCE_THRESHOLD,
)

# ── Default display colours (BGR) cycled for however many compartments exist ─
_COLOUR_PALETTE = [
    (0, 165, 255),  # orange
    (0, 200, 0),  # green
    (180, 180, 180),  # grey
    (255, 200, 0),  # cyan
    (0, 255, 255),  # yellow
    (255, 100, 100),  # light blue
    (150, 0, 255),  # magenta
    (0, 255, 150),  # mint
]


def _make_colours(n: int) -> dict[int, tuple[int, int, int]]:
    """Build a {bin_id: BGR colour} dict for *n* compartments."""
    return {i: _COLOUR_PALETTE[i % len(_COLOUR_PALETTE)] for i in range(n)}


# ── HUD drawing ─────────────────────────────────────────────────────────────


def draw_overlay(
    frame,
    result: dict | None,
    output_bin: int,
    fps: float,
    bin_names: dict[int, str],
    bin_colours: dict[int, tuple[int, int, int]],
):
    """Draw status HUD on the frame."""
    h, w = frame.shape[:2]

    # Semi-transparent top bar
    overlay = frame.copy()
    cv2.rectangle(overlay, (0, 0), (w, 60), (20, 20, 20), -1)
    cv2.addWeighted(overlay, 0.7, frame, 0.3, 0, frame)

    if result is None:
        # Still loading / first frame
        cv2.putText(
            frame,
            "STARTING...",
            (15, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.0,
            (0, 200, 255),
            2,
            cv2.LINE_AA,
        )
    elif output_bin == 0:
        # Uncertain
        cv2.putText(
            frame,
            "UNCERTAIN (0)",
            (15, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.0,
            (100, 100, 255),
            2,
            cv2.LINE_AA,
        )
    else:
        bin_internal = result["bin_id"]
        colour = bin_colours.get(bin_internal, (255, 255, 255))
        cv2.putText(
            frame,
            f"BIN {output_bin}: {result['bin_name'].upper()} ({result['confidence']:.0%})",
            (15, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.0,
            colour,
            2,
            cv2.LINE_AA,
        )

    # FPS
    cv2.putText(
        frame,
        f"FPS: {fps:.0f}",
        (w - 130, 40),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (140, 140, 140),
        1,
        cv2.LINE_AA,
    )

    # Arduino output indicator
    cv2.putText(
        frame,
        f"-> Arduino: {output_bin}",
        (w - 220, h - 50),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.65,
        (0, 255, 0),
        2,
        cv2.LINE_AA,
    )

    # Big bin number in centre when confident
    if result is not None and output_bin > 0:
        bin_internal = result["bin_id"]
        colour = bin_colours.get(bin_internal, (255, 255, 255))

        label = str(output_bin)
        font_scale = 8.0
        thickness = 16
        (tw, th), _ = cv2.getTextSize(
            label, cv2.FONT_HERSHEY_SIMPLEX, font_scale, thickness
        )
        cx, cy = (w - tw) // 2, (h + th) // 2 - 30

        # Shadow
        cv2.putText(
            frame,
            label,
            (cx + 4, cy + 4),
            cv2.FONT_HERSHEY_SIMPLEX,
            font_scale,
            (0, 0, 0),
            thickness + 4,
            cv2.LINE_AA,
        )
        # Main
        cv2.putText(
            frame,
            label,
            (cx, cy),
            cv2.FONT_HERSHEY_SIMPLEX,
            font_scale,
            colour,
            thickness,
            cv2.LINE_AA,
        )

        # Sub-label
        sub = f"{result['bin_name'].upper()} ({result['confidence']:.0%})"
        (sw, _), _ = cv2.getTextSize(sub, cv2.FONT_HERSHEY_SIMPLEX, 0.9, 2)
        cv2.putText(
            frame,
            sub,
            ((w - sw) // 2, cy + 70),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            colour,
            2,
            cv2.LINE_AA,
        )

        # Coloured border
        cv2.rectangle(frame, (0, 0), (w - 1, h - 1), colour, 6)

    # Bottom bar
    overlay2 = frame.copy()
    cv2.rectangle(overlay2, (0, h - 35), (w, h), (20, 20, 20), -1)
    cv2.addWeighted(overlay2, 0.65, frame, 0.35, 0, frame)
    cv2.putText(
        frame,
        "[Q] Quit  [S] Screenshot",
        (15, h - 12),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.45,
        (130, 130, 130),
        1,
        cv2.LINE_AA,
    )


# ── Threaded frame reader ───────────────────────────────────────────────────
# OpenCV's VideoCapture buffers multiple frames from network streams.
# While CLIP is classifying one frame, stale frames pile up in the buffer
# causing visible lag.  This class runs a background thread that
# continuously drains the buffer, keeping only the very latest frame.


class ThreadedCamera:
    """Wrap cv2.VideoCapture with a background reader thread.

    Always returns the most recent frame — no buffer lag.
    """

    def __init__(self, source):
        self.cap = cv2.VideoCapture(source)
        self._lock = threading.Lock()
        self._frame = None
        self._ret = False
        self._running = False

        if self.cap.isOpened():
            # Try to minimise OpenCV's internal buffer
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            self._running = True
            self._thread = threading.Thread(target=self._reader, daemon=True)
            self._thread.start()

    def _reader(self):
        """Continuously grab frames in the background."""
        while self._running:
            try:
                ret, frame = self.cap.read()
            except cv2.error:
                continue
            with self._lock:
                self._ret = ret
                self._frame = frame
            if not ret:
                break

    def isOpened(self) -> bool:
        return self.cap.isOpened()

    def read(self):
        """Return the latest frame (never stale)."""
        with self._lock:
            return self._ret, self._frame.copy() if self._frame is not None else None

    def set(self, prop, value):
        return self.cap.set(prop, value)

    def get(self, prop):
        return self.cap.get(prop)

    def release(self):
        self._running = False
        self.cap.release()


# ── URL helpers ─────────────────────────────────────────────────────────────


def _resolve_stream_url(url: str) -> str:
    """Auto-fix common IP Webcam URL mistakes.

    - https → http  (IP Webcam does not use TLS)
    - Append /video if missing (IP Webcam needs it for MJPEG stream)
    - Try the corrected URL first; if it doesn't connect, try variants
    """
    original = url.strip()
    fixed = original

    # Fix 1: https → http (IP Webcam / DroidCam use plain HTTP)
    if fixed.lower().startswith("https://"):
        fixed = "http://" + fixed[len("https://") :]
        print(
            f"[smartbin] Auto-fixed https → http: {fixed}",
            file=sys.stderr,
        )

    # Fix 2: strip trailing slash
    fixed = fixed.rstrip("/")

    # Fix 3: append /video if not already present
    # Common stream paths: /video, /videofeed, /shot.jpg
    known_paths = ("/video", "/videofeed", "/shot.jpg", "/mjpegfeed", "/stream")
    has_path = any(fixed.lower().endswith(p) for p in known_paths)

    if not has_path:
        # Build candidate URLs to try
        candidates = [
            fixed + "/video",  # IP Webcam (Android) standard
            fixed + "/videofeed",  # some IP Webcam versions
            fixed,  # raw URL as-is (maybe it works)
        ]
        print(
            "[smartbin] URL has no /video path — will try candidates:",
            file=sys.stderr,
        )
        for c in candidates:
            print(f"[smartbin]   → {c}", file=sys.stderr)

        for candidate in candidates:
            test_cap = cv2.VideoCapture(candidate)
            if test_cap.isOpened():
                ret, _ = test_cap.read()
                test_cap.release()
                if ret:
                    print(
                        f"[smartbin] Connected successfully: {candidate}",
                        file=sys.stderr,
                    )
                    return candidate
            test_cap.release()

        # None worked — return the most likely one so the main code
        # can give a clear error
        print(
            f"[smartbin] None of the candidates responded — using {candidates[0]}",
            file=sys.stderr,
        )
        return candidates[0]

    # URL already has a known path
    if fixed != original:
        print(f"[smartbin] Using corrected URL: {fixed}", file=sys.stderr)
    return fixed


# ── Main loop ───────────────────────────────────────────────────────────────


def _post_to_server(server_url: str, bin_num: int) -> bool:
    """POST the confirmed bin number to the Flask mailbox server."""
    url = server_url.rstrip("/") + "/api/bin"
    try:
        resp = requests.post(url, json={"bin": bin_num}, timeout=5)
        resp.raise_for_status()
        print(
            f"[smartbin] Posted bin {bin_num} to server → {resp.json()}",
            file=sys.stderr,
        )
        return True
    except requests.ConnectionError:
        print(
            f"[smartbin] ERROR: Cannot reach server at {url}. Is server.py running?",
            file=sys.stderr,
        )
        return False
    except requests.RequestException as exc:
        print(f"[smartbin] ERROR: Server POST failed: {exc}", file=sys.stderr)
        return False


def run(
    camera_index: int = CAMERA_INDEX,
    camera_url: str | None = None,
    device: str = "auto",
    model_name: str | None = None,
    no_display: bool = False,
    confidence_threshold: float = CONFIDENCE_THRESHOLD,
    classify_interval: int = 5,
    save_dir: str = "screenshots",
    once: bool = False,
    confirm_count: int = 3,
    server_url: str | None = None,
):
    # ── Load classifier ─────────────────────────────────────────────────
    print("[smartbin] Loading CLIP model...", file=sys.stderr)
    if model_name:
        classifier = WasteClassifier(model_name=model_name, device=device)
    else:
        classifier = WasteClassifier(device=device)
    print("[smartbin] Model ready.", file=sys.stderr)

    # ── Open camera (local index OR network URL) ────────────────────────
    is_network = camera_url is not None
    if is_network:
        source = _resolve_stream_url(camera_url)
        print(f"[smartbin] Opening phone stream: {source}", file=sys.stderr)
    else:
        source = camera_index
        print(f"[smartbin] Opening local camera {camera_index}...", file=sys.stderr)

    # Use threaded reader for network streams to eliminate buffer lag
    if is_network:
        cap = ThreadedCamera(source)
        # Give the reader thread a moment to grab the first frame
        time.sleep(0.5)
    else:
        cap = cv2.VideoCapture(source)

    if not cap.isOpened():
        print(f"[smartbin] ERROR: Cannot open camera source: {source}", file=sys.stderr)
        if camera_url:
            print(
                "[smartbin] HINT: Check that the phone app is running, the URL is "
                "correct, and both devices are on the same Wi-Fi network.\n"
                "[smartbin] Common IP Webcam URLs:\n"
                "[smartbin]   Android IP Webcam:  http://<phone-ip>:8080/video\n"
                "[smartbin]   DroidCam:           http://<phone-ip>:4747/video\n"
                "[smartbin] Make sure to use http (not https) and include /video at the end.",
                file=sys.stderr,
            )
        sys.exit(1)

    # Only set resolution for local cameras — network streams set their own
    if not is_network:
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)
        cap.set(cv2.CAP_PROP_FPS, CAMERA_FPS)

    actual_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    actual_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    source_label = camera_url or f"local camera {camera_index}"
    mode_label = "threaded" if is_network else "direct"
    print(
        f"[smartbin] Camera: {actual_w}x{actual_h} ({source_label}) [{mode_label}]",
        file=sys.stderr,
    )

    # ── Window ──────────────────────────────────────────────────────────
    window_name = "Smart Sorting Bin"
    if not no_display:
        cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)

    os.makedirs(save_dir, exist_ok=True)

    # ── Read dynamic compartment info from the classifier ───────────────
    bin_names = classifier.bin_names
    bin_colours = _make_colours(classifier.num_bins)

    # ── State ───────────────────────────────────────────────────────────
    current_result: dict | None = None
    output_bin = 0  # what we're sending to ESP32 right now
    last_posted_bin = 0  # track last bin posted to server (for debounce)

    fps = 0.0
    prev_time = time.time()
    frame_idx = 0

    # ── Once-mode state (detect → confirm → print → exit) ──────────────
    consecutive_bin = 0  # which bin we're seeing consecutively
    consecutive_count = 0  # how many times in a row

    # ── Hot-reload timer ────────────────────────────────────────────────
    RELOAD_INTERVAL = 10  # seconds between compartment override checks
    last_reload_check = time.time()

    if once:
        print(
            f"[smartbin] ONCE mode: will detect, confirm {confirm_count}x, "
            f"print result, and exit.",
            file=sys.stderr,
        )
    else:
        print("[smartbin] Running. Streaming bin numbers to stdout.", file=sys.stderr)
    legend = ", ".join(f"{i + 1}={bin_names[i]}" for i in sorted(bin_names))
    print(f"[smartbin] 0=uncertain, {legend}", file=sys.stderr)

    try:
        while True:
            ret, frame = cap.read()
            if not ret or frame is None:
                if is_network:
                    # Network hiccup — skip this cycle instead of crashing
                    time.sleep(0.05)
                    continue
                print("[smartbin] ERROR: Camera read failed.", file=sys.stderr)
                break

            frame_idx += 1

            # FPS
            now = time.time()
            dt = now - prev_time
            if dt > 0:
                fps = 0.9 * fps + 0.1 * (1.0 / dt)
            prev_time = now

            # ── Hot-reload compartments from UI edits ───────────────────
            if now - last_reload_check >= RELOAD_INTERVAL:
                last_reload_check = now
                try:
                    if classifier.reload_compartments():
                        bin_names = classifier.bin_names
                        bin_colours = _make_colours(classifier.num_bins)
                        legend = ", ".join(
                            f"{i + 1}={bin_names[i]}" for i in sorted(bin_names)
                        )
                        print(
                            f"[smartbin] Reloaded compartments: 0=uncertain, {legend}",
                            file=sys.stderr,
                        )
                except Exception as exc:
                    print(f"[smartbin] Reload check failed: {exc}", file=sys.stderr)

            # ── Classify every N frames ─────────────────────────────────
            if frame_idx % classify_interval == 0:
                try:
                    result = classifier.predict(frame)
                    confidence = result["confidence"]
                    bin_internal = result["bin_id"]
                    current_result = result

                    if confidence >= confidence_threshold:
                        output_bin = bin_internal + 1  # 1–4
                    else:
                        output_bin = 0  # uncertain

                except Exception as exc:
                    print(f"[smartbin] Classification error: {exc}", file=sys.stderr)
                    output_bin = 0

                # ── Once mode: track consecutive confident readings ──────
                if once:
                    if output_bin > 0 and output_bin == consecutive_bin:
                        consecutive_count += 1
                        print(
                            f"[smartbin] Confirming bin {output_bin} "
                            f"({consecutive_count}/{confirm_count})…",
                            file=sys.stderr,
                        )
                    elif output_bin > 0:
                        # New confident bin — start counting
                        consecutive_bin = output_bin
                        consecutive_count = 1
                        print(
                            f"[smartbin] Detected bin {output_bin} "
                            f"({consecutive_count}/{confirm_count})…",
                            file=sys.stderr,
                        )
                    else:
                        # Uncertain — reset
                        if consecutive_count > 0:
                            print(
                                "[smartbin] Uncertain — resetting confirmation.",
                                file=sys.stderr,
                            )
                        consecutive_bin = 0
                        consecutive_count = 0

                    if consecutive_count >= confirm_count:
                        # Confirmed! Print the single integer and exit.
                        name = bin_names.get(consecutive_bin - 1, "?")
                        conf = current_result["confidence"] if current_result else 0
                        print(
                            f"[smartbin] ✓ Confirmed: bin {consecutive_bin} "
                            f"({name}) at {conf:.0%} confidence — exiting.",
                            file=sys.stderr,
                        )
                        # POST to server if configured
                        if server_url:
                            _post_to_server(server_url, consecutive_bin)
                        # Print to stdout
                        print(consecutive_bin, flush=True)
                        break
                else:
                    # Continuous mode — print every cycle
                    print(output_bin, flush=True)
                    # POST to server when bin changes (debounced)
                    if server_url and output_bin != last_posted_bin:
                        if _post_to_server(server_url, output_bin):
                            last_posted_bin = output_bin

            # ── Display ─────────────────────────────────────────────────
            if not no_display:
                display = frame.copy()
                draw_overlay(
                    display, current_result, output_bin, fps, bin_names, bin_colours
                )
                cv2.imshow(window_name, display)

                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), ord("Q"), 27):
                    print("[smartbin] Quitting.", file=sys.stderr)
                    break
                elif key in (ord("s"), ord("S")):
                    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                    path = os.path.join(save_dir, f"smartbin_{ts}.jpg")
                    cv2.imwrite(path, frame)
                    print(f"[smartbin] Screenshot: {path}", file=sys.stderr)
            else:
                # Headless — small sleep to not spin CPU
                time.sleep(0.01)

    except KeyboardInterrupt:
        print("\n[smartbin] Interrupted.", file=sys.stderr)
    finally:
        cap.release()
        if not no_display:
            cv2.destroyAllWindows()
        print("[smartbin] Shutdown.", file=sys.stderr)

    # Return the confirmed bin for programmatic use
    if once and consecutive_count >= confirm_count:
        return consecutive_bin
    return 0


# ── CLI ─────────────────────────────────────────────────────────────────────


def main():
    parser = argparse.ArgumentParser(
        description="Smart sorting bin — streams bin numbers to stdout for Arduino.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Output (stdout):
  Continuously prints an integer every classification cycle:
    0 = uncertain / low confidence
    1..N = compartment number (names fetched dynamically from UniBin UI)

  All status/debug goes to stderr, so stdout is a clean stream:
    python camera.py --no-display | python esp32_bridge.py
    python camera.py --no-display > COM3

Once mode (recommended for ESP32):
  Detects a single item, confirms it N times, prints ONE integer, and exits:
    python camera.py --once --url http://192.168.1.42:8080/video
    python camera.py --once --confirm 5 --url http://192.168.1.42:8080/video

Once mode + server (ESP32 over WiFi):
  Posts the result to the Flask mailbox server for the ESP32 to fetch:
    1. Start server:  python server.py
    2. Run camera:    python camera.py --once --server http://localhost:5000 --url http://phone:8080/video
    3. ESP32 polls:   GET http://<pc-ip>:5000/api/bin

Phone camera (IP Webcam):
  1. Install "IP Webcam" on your Android phone (or "IPCam" on iOS)
  2. Start server in the app — note the URL shown (e.g. http://192.168.1.42:8080)
  3. Run:  python camera.py --once --url http://192.168.1.42:8080/video
        """,
    )
    parser.add_argument(
        "--camera",
        type=int,
        default=CAMERA_INDEX,
        help=f"Camera index (default: {CAMERA_INDEX})",
    )
    parser.add_argument(
        "--url",
        type=str,
        default=None,
        help="Phone camera stream URL (e.g. http://192.168.1.42:8080/video). "
        "Overrides --camera when provided.",
    )
    parser.add_argument(
        "--device",
        type=str,
        default="auto",
        help="Torch device: 'auto', 'cuda', 'cpu'",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="Override CLIP model name",
    )
    parser.add_argument(
        "--no-display",
        action="store_true",
        help="Headless mode — no window, just streams bin numbers",
    )
    parser.add_argument(
        "--confidence",
        type=float,
        default=CONFIDENCE_THRESHOLD,
        help=f"Minimum confidence to output 1-4 instead of 0 (default: {CONFIDENCE_THRESHOLD})",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=5,
        help="Classify every N frames (default: 5)",
    )
    parser.add_argument(
        "--save-dir",
        type=str,
        default="screenshots",
        help="Screenshot directory",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Detect ONE item confidently then exit. Prints a single integer to "
        "stdout. Best for ESP32 — run this per item, read the output, act on it.",
    )
    parser.add_argument(
        "--confirm",
        type=int,
        default=3,
        help="In --once mode, require N consecutive identical confident readings "
        "before committing (default: 3). Higher = more reliable, slower.",
    )
    parser.add_argument(
        "--server",
        type=str,
        default=None,
        help="Flask server URL to POST results to (e.g. http://localhost:5000).",
    )
    args = parser.parse_args()

    result = run(
        camera_index=args.camera,
        camera_url=args.url,
        device=args.device,
        model_name=args.model,
        no_display=args.no_display,
        confidence_threshold=args.confidence,
        classify_interval=args.interval,
        save_dir=args.save_dir,
        once=args.once,
        confirm_count=args.confirm,
        server_url=args.server,
    )

    # Exit with the bin number as the exit code (useful for scripts)
    if args.once:
        sys.exit(result)


if __name__ == "__main__":
    main()
