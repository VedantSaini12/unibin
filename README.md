# 🗑️ Waste Classification System

> **Zero-shot waste classification powered by OpenAI CLIP via HuggingFace Transformers.**
> No training required — works out of the box for sorting waste into 4 bins.

Built for **HackLDN 🇬🇧**

---

## 📦 Bins

| Bin ID | Category | Colour | Examples |
|--------|----------|--------|----------|
| **0** | 📦 Paper / Card | Orange | Cardboard boxes, newspapers, envelopes, magazines, pizza boxes, cereal boxes |
| **1** | 🍌 Organic / Food | Green | Banana peels, apple cores, coffee grounds, food scraps, tea bags, egg shells |
| **2** | 🫙 Glass | Blue | Glass bottles, jars, wine bottles, mason jars, sauce jars |
| **3** | ♻️ Recyclable | Yellow | Plastic bottles, aluminum cans, tin cans, plastic containers, foil trays |

---

## 🚀 Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

> **Note:** If you have an NVIDIA GPU and want faster inference, install the CUDA-enabled PyTorch wheel:
> ```bash
> pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124
> ```

### 2. Run the Gradio Web UI (recommended)

```bash
python app.py
```

This opens a browser-based UI at [http://localhost:7860](http://localhost:7860) where you can:
- Upload images
- Use your webcam
- Paste from clipboard
- See bin predictions with confidence scores

### 3. Run the real-time camera

```bash
python camera.py
```

Point objects at your webcam and see live classification overlays.

**Camera controls:**
| Key | Action |
|-----|--------|
| `Q` / `ESC` | Quit |
| `S` | Save screenshot |
| `SPACE` | Force re-classify current frame |
| `F` | Toggle fullscreen |

### 4. Classify a single image

```bash
python predict.py photo.jpg
```

**Options:**
```bash
python predict.py photo.jpg --json          # JSON output
python predict.py ./images/ --batch          # Classify all images in a folder
python predict.py photo.jpg --top-k 2       # Show top 2 predictions
python predict.py photo.jpg --device cpu     # Force CPU inference
```

---

## 🏗️ Project Structure

```
hackldn/
├── config.py          # Central configuration — bins, prompts, model settings
├── classifier.py      # Core WasteClassifier class (CLIP zero-shot)
├── predict.py         # CLI tool for single/batch image classification
├── camera.py          # Real-time webcam classification with overlay HUD
├── app.py             # Gradio web UI
├── requirements.txt   # Python dependencies
├── README.md          # This file
├── examples/          # (optional) Example images for the Gradio UI
└── screenshots/       # Auto-created folder for camera screenshots
```

---

## 🧠 How It Works

This system uses **OpenAI CLIP** (Contrastive Language–Image Pre-training) for **zero-shot classification** — meaning it needs no training data or fine-tuning for your specific waste categories.

### The Pipeline

1. **Text prompts** — Each of the 4 bins has 14–18 descriptive text prompts (e.g., *"a photo of a cardboard box"*, *"a photo of a banana peel"*). These are defined in `config.py`.

2. **CLIP encoding** — Both the image and all text prompts are encoded into a shared embedding space using CLIP's vision and text encoders.

3. **Cosine similarity** — The image embedding is compared against every text prompt embedding via cosine similarity.

4. **Aggregation** — For each bin, the **top-k** (default 5) highest-scoring prompts are averaged. This makes the score robust — strong prompts dominate while weak ones are filtered out.

5. **Softmax** — The aggregated bin scores are passed through a temperature-scaled softmax to produce calibrated probabilities.

6. **Prediction** — The bin with the highest probability wins.

### Why CLIP?

- **No training required** — Works instantly on any new category by just editing text prompts
- **Generalises well** — CLIP was trained on 400M image-text pairs from the internet
- **Flexible** — Adding a new bin is as simple as adding text prompts to `config.py`
- **Fast** — Single forward pass, runs in real-time on a GPU (~30+ FPS)

---

## ⚙️ Configuration

All settings are in `config.py`:

| Setting | Default | Description |
|---------|---------|-------------|
| `CLIP_MODEL_NAME` | `openai/clip-vit-base-patch32` | HuggingFace model ID |
| `DEVICE` | `auto` | `"auto"`, `"cuda"`, or `"cpu"` |
| `CONFIDENCE_THRESHOLD` | `0.15` | Minimum confidence for a valid prediction |
| `CAMERA_INDEX` | `0` | Webcam device index |
| `CAMERA_WIDTH` | `1280` | Camera resolution width |
| `CAMERA_HEIGHT` | `720` | Camera resolution height |
| `INFERENCE_EVERY_N_FRAMES` | `5` | Run CLIP every N frames (camera mode) |

### Customising Bin Prompts

The text prompts in `BIN_PROMPTS` are the most important part of the system. To improve accuracy for specific items:

1. Open `config.py`
2. Add descriptive prompts to the relevant bin in `BIN_PROMPTS`
3. Use the format `"a photo of a <specific item>"`
4. More specific prompts work better than generic ones

**Example — adding a new prompt for paper cups:**
```python
BIN_PROMPTS = {
    0: [
        # ... existing prompts ...
        "a photo of a disposable paper coffee cup",
    ],
    # ...
}
```

---

## 🐍 Python API

Use the classifier programmatically in your own code:

```python
from classifier import WasteClassifier

# Initialise (loads CLIP model)
clf = WasteClassifier()

# Classify from file path
result = clf.predict("photo.jpg")
print(result["bin_id"])      # 0
print(result["bin_name"])    # "paper/card"
print(result["confidence"])  # 0.92

# Classify from PIL Image
from PIL import Image
img = Image.open("bottle.jpg")
result = clf.predict(img)

# Classify from numpy array (e.g., OpenCV frame)
import cv2
frame = cv2.imread("can.jpg")
result = clf.predict(frame)

# Convenience method — returns (bin_id, bin_name, confidence)
bin_id, bin_name, conf = clf.predict_top("trash.jpg")

# Pretty-print
print(clf.format_result(result, verbose=True))
```

### Result Dictionary

```python
{
    "bin_id": 0,                          # Integer bin ID (0–3)
    "bin_name": "paper/card",             # Human-readable bin name
    "confidence": 0.923,                  # Softmax probability for top bin
    "scores": {0: 0.923, 1: 0.02, ...},  # All bin probabilities
    "raw_scores": {0: 0.31, 1: 0.24, ...},  # Pre-softmax CLIP similarities
    "prompt_scores": {                    # Per-prompt similarity scores
        0: [("a photo of a cardboard box", 0.34), ...],
        ...
    }
}
```

---

## 🖥️ Hardware Requirements

| Mode | Minimum | Recommended |
|------|---------|-------------|
| **Single image** | Any CPU | GPU (CUDA) |
| **Web UI** | Any CPU | GPU (CUDA) |
| **Real-time camera** | GPU (CUDA) | GPU with ≥4GB VRAM |

The CLIP ViT-B/32 model uses ~500MB of VRAM. On CPU, single-image inference takes ~1–2 seconds. On a GPU (e.g., RTX 4050), inference takes ~20–50ms.

---

## 🤗 Deploying to HuggingFace Spaces

1. Create a new Space on [huggingface.co/spaces](https://huggingface.co/spaces) with the **Gradio** SDK
2. Upload all project files
3. The entry point is `app.py`
4. HuggingFace will auto-detect `requirements.txt` and install dependencies

---

## 🔧 Troubleshooting

### Camera not opening
- Try a different camera index: `python camera.py --camera 1`
- Make sure no other app is using the camera
- On Windows, install `opencv-contrib-python` (not `opencv-python-headless`)

### Slow inference
- Install CUDA-enabled PyTorch: `pip install torch --index-url https://download.pytorch.org/whl/cu124`
- Increase `INFERENCE_EVERY_N_FRAMES` in `config.py` for smoother camera FPS
- Use the smaller model: set `CLIP_MODEL_NAME = "openai/clip-vit-base-patch16"` (slightly faster)

### Wrong predictions
- Check `config.py` and add more specific prompts for the item type
- Ensure good lighting and a clear view of the object
- CLIP works best with single objects on simple backgrounds

### Import errors
- Make sure you're in the `hackldn/` directory when running scripts
- Run `pip install -r requirements.txt` to install all dependencies

---

## 📄 License

MIT — built for HackLDN 2024.