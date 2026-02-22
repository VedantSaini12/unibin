"""
Waste Classification Configuration
===================================
Central configuration for the HuggingFace CLIP-based waste classifier.
Compartment names and prompts are fetched dynamically from the UI data
source (see compartments.py) — nothing is hardcoded here.

Output bin numbers (1–N) are derived at runtime from whatever
compartments the UniBin dashboard defines.
"""

# ── Model Settings ──────────────────────────────────────────────────────────
CLIP_MODEL_NAME = "openai/clip-vit-base-patch32"
DEVICE = "auto"  # "auto", "cuda", "cpu"
CONFIDENCE_THRESHOLD = 0.55  # minimum confidence to commit to a bin number

# ── Camera Settings ─────────────────────────────────────────────────────────
CAMERA_INDEX = 0
CAMERA_WIDTH = 1280
CAMERA_HEIGHT = 720
CAMERA_FPS = 30

# ── Gradio / Web UI ────────────────────────────────────────────────────────
GRADIO_SHARE = False
GRADIO_SERVER_PORT = 7860
