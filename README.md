# ♻️ UniBin — AI-Powered Smart Waste Sorting System

> **Zero-shot waste classification powered by OpenAI CLIP, with real-time hardware integration via Arduino, ultrasonic sensors, and a live Streamlit dashboard.**

Built for **HackLDN 🇬🇧**

---

## 📐 Architecture

```
┌─────────────┐    MJPEG     ┌─────────────┐  POST /api/bin  ┌─────────────┐
│ Phone Camera│───stream────▶│  camera.py   │───────────────▶│  server.py  │
│ (IP Webcam) │              │ CLIP classify│                 │   (Flask)   │
└─────────────┘              └─────────────┘                 └──────┬──────┘
                                                                    │
                                                       GET /api/bin │
                                                                    ▼
┌─────────────┐   Serial    ┌─────────────┐  poll + POST    ┌─────────────┐
│   Arduino   │◀───────────▶│  bridge.py   │───/api/fill───▶│  server.py  │
│  Uno + HC-  │  FILL:xx.x  │  (USB serial │                │   (Flask)   │
│  SR04 ultra-│  + bin int   │   bridge)    │                └──────┬──────┘
│  sonic      │              └─────────────┘                        │
└─────────────┘                                        GET /api/fill│
                                                                    ▼
                                                             ┌─────────────┐
                                                             │  Streamlit  │
                                                             │  Dashboard  │
                                                             │  (ui/app.py)│
                                                             └─────────────┘
```

### Data Flow

1. **Phone camera** streams live video via IP Webcam (MJPEG)
2. **camera.py** reads frames, runs CLIP zero-shot classification, and POSTs the detected bin number (1–4) to the Flask server
3. **server.py** stores the bin number in a one-shot mailbox and fill levels from ultrasonic sensors
4. **bridge.py** polls the server for pending bin numbers and sends them to the Arduino over USB serial. It also reads `FILL:xx.x` lines from the Arduino (ultrasonic sensor data) and POSTs them back to the server at `/api/fill`
5. **Arduino** receives the bin integer, actuates the sorting mechanism, and continuously sends ultrasonic fill-level readings back over serial
6. **Streamlit dashboard** polls `/api/fill` and only refreshes the UI when new sensor data arrives (version-based, not timer-based)

---

## 📦 Bin Categories

| Bin ID | Category | Colour | Examples |
|--------|----------|--------|----------|
| **1** | 📦 Paper / Card | Orange | Cardboard boxes, newspapers, envelopes, magazines |
| **2** | 🍌 Organic / Food Waste | Green | Banana peels, apple cores, coffee grounds, food scraps |
| **3** | 🫙 Glass | Blue | Glass bottles, jars, wine bottles |
| **4** | ♻️ Recyclable | Yellow | Plastic bottles, aluminium cans, tin cans, plastic containers |

> `0` = idle / no detection

---

## 🚀 Setup on a Remote Machine

### Prerequisites

- **Python 3.10+**
- **Git**
- **pip**
- **Arduino IDE** (only on the machine with the Arduino plugged in)
- **Phone with IP Webcam app** (Android) or any MJPEG camera stream

### 1. Clone the repo

```bash
git clone <your-repo-url>
cd hackldn
```

### 2. Create a virtual environment

```bash
python -m venv venv
```

**Activate it:**

| OS | Command |
|----|---------|
| Windows | `venv\Scripts\activate` |
| macOS / Linux | `source venv/bin/activate` |

### 3. Install dependencies

```bash
pip install -r requirements.txt
pip install -r ui/requirements.txt
```

> **GPU acceleration (optional but recommended):**
> ```bash
> pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124
> ```
> This gives ~30+ FPS on camera classification vs ~1 FPS on CPU.

### 4. First-time model download

CLIP model weights (~600MB) are downloaded automatically on first run. **You need internet access for this.** After the first download, the model is cached locally in `~/.cache/huggingface/` and works offline.

---

## 🏃 Running the Full Pipeline

You need **4 terminals** (or processes). Start them in this order:

### Terminal 1 — Flask Server

```bash
python server.py --host 0.0.0.0 --port 5000
```

This is the central hub. Everything talks to it.

**Verify it's running:**
```bash
curl http://localhost:5000/api/status
```

### Terminal 2 — Camera Classifier

```bash
python camera.py --once --url http://<phone-ip>:8080/video --server http://localhost:5000 --confirm 3
```

| Flag | What it does |
|------|-------------|
| `--once` | Detect one item, report it, then exit |
| `--url` | MJPEG stream URL from your phone's IP Webcam app |
| `--server` | Where to POST the detected bin number |
| `--confirm 3` | Require 3 consecutive matching detections before confirming (reduces false positives) |

**For continuous mode** (keeps running, classifies every item):
```bash
python camera.py --url http://<phone-ip>:8080/video --server http://localhost:5000
```

**Using a USB webcam instead of a phone:**
```bash
python camera.py --once --server http://localhost:5000 --confirm 3
```

### Terminal 3 — Arduino Bridge

> **Before running:** Upload the Arduino sketch to your Uno via Arduino IDE. Make sure the Serial Monitor is **closed** — only one process can use the serial port.

```bash
python bridge.py --port COM4
```

| Flag | What it does |
|------|-------------|
| `--port COM4` | Serial port where Arduino is connected (use `--list` to find it) |
| `--api` | Server URL (defaults to `http://localhost:5000`) |
| `--baud` | Baud rate (defaults to `9600`) |

**Find your Arduino's port:**
```bash
python bridge.py --list
```

**What bridge.py does:**
- Polls `GET /api/bin` — if camera.py detected something, sends the bin integer to Arduino over serial
- Reads `FILL:xx.x` lines from Arduino — POSTs them to `POST /api/fill` on the server
- The Arduino should print fill levels in this exact format: `FILL:45.7`

### Terminal 4 — Streamlit Dashboard

```bash
cd ui
streamlit run app.py
```

Opens at [http://localhost:8501](http://localhost:8501). The dashboard:
- Shows all 4 compartment fill levels as progress bars
- Auto-updates **only when new sensor data arrives** (no constant polling)
- Allows editing compartment names/icons via the edit button

---

## 🔌 Arduino Setup

### Wiring (HC-SR04 Ultrasonic Sensor)

| HC-SR04 Pin | Arduino Pin |
|-------------|-------------|
| VCC | 5V |
| GND | GND |
| TRIG | Pin 9 (or your choice) |
| ECHO | Pin 10 (or your choice) |

### Arduino Sketch — Ultrasonic Fill Level

The Arduino must print fill levels in the format `FILL:xx.x` over serial. Here's the key function:

```cpp
void scan() {
  float raw = sr04.Distance();

  // Convert to fill percentage
  // Offset: subtract 12cm for sensor mounting distance from bin top
  // Bin depth: 23cm usable range
  float actual = raw - 12.0;
  float percent = (actual / 23.0) * 100.0;

  // Clamp to 0-100
  if (percent < 0.0) percent = 0.0;
  if (percent > 100.0) percent = 100.0;

  // Print in the format bridge.py expects
  Serial.print("FILL:");
  Serial.println(percent, 1);  // 1 decimal place

  delay(1000);
}
```

> **Important:** Adjust the offset (`12.0`) and bin depth (`23.0`) to match your physical bin dimensions.

The Arduino also receives single-byte integers (0–4) from bridge.py over serial, indicating which compartment to sort into.

---

## 🌐 Server API Reference

All endpoints are served by `server.py` (Flask).

### Bin Mailbox

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/bin` | Set pending bin — body: `{"bin": 3}` |
| `GET` | `/api/bin` | Fetch pending bin (auto-clears after read) |
| `GET` | `/api/bin?peek=1` | Fetch without clearing (debug) |
| `GET` | `/api/status` | Health check + stats |

### Fill Levels (Ultrasonic Sensor)

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/fill` | Set fill level — body: `{"compartment": 3, "percent": 45.7}` |
| `GET` | `/api/fill` | Get all fill levels + version counter |

The `GET /api/fill` response includes a `version` field that increments on every POST. The Streamlit dashboard uses this to know when to refresh — it only updates the UI when the version changes.

**Example response:**
```json
{
  "fill": {"0": 0.0, "1": 0.0, "2": 0.0, "3": 45.7},
  "names": {"0": "Paper/card", "1": "Organic/Food Waste", "2": "Glass", "3": "Recyclable"},
  "version": 12
}
```

---

## 🏗️ Project Structure

```
hackldn/
├── server.py            # Flask API server — central mailbox + fill level store
├── camera.py            # CLIP classifier — reads camera, POSTs bin to server
├── bridge.py            # USB serial bridge — Arduino ↔ server
├── classifier.py        # Core WasteClassifier class (CLIP zero-shot)
├── config.py            # Bin categories, CLIP prompts, model settings
├── compartments.py      # Compartment name/icon management
├── predict.py           # CLI tool for single/batch image classification
├── app.py               # Gradio web UI (standalone classifier demo)
├── requirements.txt     # Python dependencies (server, camera, bridge)
├── ui/
│   ├── app.py           # Streamlit dashboard
│   ├── arduino_client.py# Fetches data from server API for the dashboard
│   ├── esp32_client.py  # ESP32 client (legacy, kept for reference)
│   ├── mock_data.py     # Fallback data when server is offline
│   └── requirements.txt # Streamlit-specific dependencies
└── .gitignore
```

---

## 🧠 How the Classifier Works

This system uses **OpenAI CLIP** (Contrastive Language–Image Pre-training) for **zero-shot classification** — no training data or fine-tuning needed.

1. **Text prompts** — Each bin has 14–18 descriptive prompts (e.g., *"a photo of a cardboard box"*) defined in `config.py`
2. **CLIP encoding** — Both the image and all text prompts are encoded into a shared embedding space
3. **Cosine similarity** — Image embedding is compared against every prompt
4. **Aggregation** — Top-k highest-scoring prompts per bin are averaged
5. **Softmax** — Temperature-scaled softmax produces calibrated probabilities
6. **Prediction** — Highest probability bin wins

### Customising Bin Prompts

Edit `config.py` → `BIN_PROMPTS` to add/remove item descriptions:

```python
BIN_PROMPTS = {
    0: [
        "a photo of a cardboard box",
        "a photo of a newspaper",
        "a photo of a disposable paper coffee cup",  # add new items here
    ],
    # ...
}
```

---

## 🐍 Python API

Use the classifier programmatically:

```python
from classifier import WasteClassifier

clf = WasteClassifier()

# From file path
result = clf.predict("photo.jpg")
print(result["bin_id"])       # 0
print(result["bin_name"])     # "paper/card"
print(result["confidence"])   # 0.92

# From PIL Image
from PIL import Image
result = clf.predict(Image.open("bottle.jpg"))

# From OpenCV frame (numpy array)
import cv2
result = clf.predict(cv2.imread("can.jpg"))

# Quick one-liner
bin_id, bin_name, conf = clf.predict_top("trash.jpg")
```

---

## 🔧 Troubleshooting

### Server: `/api/fill` returns 404
You're running an old version of `server.py`. Kill the process and restart it:
```bash
python server.py --host 0.0.0.0 --port 5000
```

### Bridge: serial port in use
Only one process can use a serial port. Close the Arduino IDE Serial Monitor before running bridge.py. On Windows, find and kill lingering processes:
```bash
tasklist | findstr python
taskkill /PID <pid> /F
```

### Camera: can't connect to phone stream
- Make sure your phone and PC are on the same WiFi network
- Check the IP Webcam app shows the stream URL (usually `http://<phone-ip>:8080/video`)
- Test in a browser first before pointing camera.py at it

### Dashboard: fill levels not updating
1. Check server is running: `curl http://localhost:5000/api/fill`
2. Check bridge is receiving data: look for `[bridge] ← Arduino: Recyclable fill = xx%` in bridge.py terminal
3. Check Arduino is sending `FILL:xx.x` format (not raw distance numbers)

### CLIP model download fails
You need internet for the first run. If DNS fails, try:
```bash
pip install huggingface_hub
huggingface-cli download openai/clip-vit-base-patch32
```
After the first download, everything works offline from cache.

### Wrong predictions
- Add more specific prompts to `config.py` for the misclassified item
- Ensure good lighting and a clear view of the object
- Use `--confirm 3` or higher to require multiple consecutive matching detections

---

## 🖥️ Hardware Requirements

| Component | Minimum | Recommended |
|-----------|---------|-------------|
| **Classifier (camera.py)** | Any CPU (~1 FPS) | NVIDIA GPU with ≥4GB VRAM (~30+ FPS) |
| **Server (server.py)** | Any machine | Same machine as bridge.py |
| **Dashboard (ui/app.py)** | Any machine | Any machine with a browser |
| **Arduino** | Arduino Uno | Arduino Uno + HC-SR04 |

> CLIP ViT-B/32 uses ~500MB VRAM. On CPU, single-image inference is ~1–2s. On GPU (e.g., RTX 4050), it's ~20–50ms.

---

## 📄 License

MIT — built for HackLDN 2025.