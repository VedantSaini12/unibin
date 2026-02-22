"""
Waste Classification — Gradio Web UI
======================================
A simple, polished Gradio interface that lets users upload or capture
waste images and see which compartment they belong to.

Compartment names and icons are fetched dynamically from the UniBin
dashboard data source — nothing is hardcoded.

Run:
    python app.py
Then open http://localhost:7860 in your browser.
"""

import gradio as gr
import numpy as np
from PIL import Image

from classifier import WasteClassifier
from compartments import fetch_compartments, get_bin_icons, get_bin_names
from config import GRADIO_SERVER_PORT, GRADIO_SHARE

# ── Initialise classifier (loads CLIP model once at startup) ────────────────
print("Starting Waste Classifier Web UI...")
clf = WasteClassifier()

# ── Pull dynamic compartment info ───────────────────────────────────────────
_compartments = fetch_compartments()
BIN_NAMES = get_bin_names(_compartments)
BIN_ICONS = get_bin_icons(_compartments)

# Colour palette — cycled for however many compartments exist
_CSS_PALETTE = [
    "#FF8C00",  # orange
    "#2ECC40",  # green
    "#AAAAAA",  # grey
    "#0074D9",  # blue
    "#FFD700",  # gold
    "#FF4136",  # red
    "#B10DC9",  # purple
    "#2ECC71",  # emerald
]
BIN_CSS_COLOURS = {i: _CSS_PALETTE[i % len(_CSS_PALETTE)] for i in BIN_NAMES}


def classify_image(image: np.ndarray | Image.Image | None) -> tuple[str, dict, str]:
    """
    Classify an uploaded image and return:
    - result_html: styled HTML block showing the predicted bin
    - label_dict: dict of {bin_name: probability} for the Gradio Label component
    - detail_text: detailed text breakdown
    """
    if image is None:
        return (
            "<div style='text-align:center; padding:20px; color:#888;'>"
            "<h2>📷 Please upload or capture an image</h2></div>",
            {},
            "No image provided.",
        )

    # Run prediction
    result = clf.predict(image)

    bin_id = result["bin_id"]
    bin_name = result["bin_name"]
    confidence = result["confidence"]
    scores = result["scores"]

    emoji = BIN_ICONS.get(bin_id, "🗑️")
    colour = BIN_CSS_COLOURS.get(bin_id, "#666")

    # ── Styled HTML result ──────────────────────────────────────────────
    bin_number = bin_id + 1
    result_html = f"""
    <div style="text-align:center; padding:24px; border-radius:16px;
                background: linear-gradient(135deg, {colour}22, {colour}44);
                border: 3px solid {colour};">
        <div style="font-size:64px; margin-bottom:8px;">{emoji}</div>
        <h1 style="margin:0; color:{colour}; font-size:28px;">
            Bin {bin_number}: {bin_name.upper()}
        </h1>
        <p style="font-size:20px; margin-top:8px; color:#333;">
            Confidence: <strong>{confidence:.1%}</strong>
        </p>
    </div>
    """

    # ── Label dict for Gradio's Label component ─────────────────────────
    label_dict = {}
    for bid in sorted(scores):
        name = BIN_NAMES.get(bid, f"bin_{bid}")
        icon = BIN_ICONS.get(bid, "")
        label_dict[f"{icon} {name}"] = scores[bid]

    # ── Detailed text breakdown ─────────────────────────────────────────
    lines = [
        f"Prediction: Bin {bin_number} — {bin_name}",
        f"Confidence: {confidence:.2%}",
        "",
        "All bin probabilities:",
    ]
    for bid in sorted(scores):
        name = BIN_NAMES.get(bid, f"bin_{bid}")
        prob = scores[bid]
        bar = "█" * int(prob * 30) + "░" * (30 - int(prob * 30))
        marker = " ◄ SELECTED" if bid == bin_id else ""
        lines.append(f"  [{bid + 1}] {name:<20s} {bar} {prob:.1%}{marker}")

    # Show top matching prompts for the winning bin
    if "prompt_scores" in result:
        lines.append("")
        lines.append(f"Top matching descriptions for '{bin_name}':")
        top_prompts = result["prompt_scores"].get(bin_id, [])[:5]
        for prompt_text, score in top_prompts:
            lines.append(f"  {score:.4f}  {prompt_text}")

    # Show raw (pre-softmax) scores
    if "raw_scores" in result:
        lines.append("")
        lines.append("Raw CLIP similarity scores (pre-softmax):")
        for bid in sorted(result["raw_scores"]):
            name = BIN_NAMES.get(bid, f"bin_{bid}")
            raw = result["raw_scores"][bid]
            lines.append(f"  [{bid + 1}] {name:<20s} {raw:.4f}")

    detail_text = "\n".join(lines)

    return result_html, label_dict, detail_text


def build_examples_section() -> list[list[str]] | None:
    """Return example image paths if any exist, else None."""
    import os

    examples_dir = os.path.join(os.path.dirname(__file__), "examples")
    if not os.path.isdir(examples_dir):
        return None
    exts = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
    examples = [
        [os.path.join(examples_dir, f)]
        for f in sorted(os.listdir(examples_dir))
        if os.path.splitext(f)[1].lower() in exts
    ]
    return examples if examples else None


# ── Build dynamic description from compartment data ─────────────────────────


def _build_description() -> str:
    rows = ""
    for bid in sorted(BIN_NAMES):
        icon = BIN_ICONS.get(bid, "")
        name = BIN_NAMES[bid]
        num = bid + 1
        rows += f"| {icon} **{num}** | {name} |\n"

    return f"""
# ♻️ UniBin — Waste Classification

Upload or capture a photo of waste, and the AI will tell you which compartment it belongs to:

| Bin | Compartment |
|-----|-------------|
{rows}
*Powered by OpenAI CLIP — zero-shot classification, no training required.*
*Compartment names are loaded dynamically from the UniBin dashboard.*
"""


DESCRIPTION = _build_description()


# ── Build Gradio UI ─────────────────────────────────────────────────────────

with gr.Blocks(
    title="UniBin — Waste Classifier",
    theme=gr.themes.Soft(
        primary_hue="green",
        secondary_hue="orange",
    ),
    css="""
    .main-container { max-width: 900px; margin: auto; }
    footer { display: none !important; }
    """,
) as demo:
    gr.Markdown(DESCRIPTION)

    with gr.Row():
        with gr.Column(scale=1):
            image_input = gr.Image(
                label="Upload waste image",
                type="numpy",
                sources=["upload", "webcam", "clipboard"],
                height=400,
            )
            classify_btn = gr.Button(
                "🔍 Classify Waste",
                variant="primary",
                size="lg",
            )

        with gr.Column(scale=1):
            result_display = gr.HTML(
                value="<div style='text-align:center; padding:40px; color:#aaa;'>"
                "<h2>⬅️ Upload an image to get started</h2></div>",
                label="Result",
            )
            confidence_label = gr.Label(
                label="Compartment Probabilities",
                num_top_classes=len(BIN_NAMES),
            )

    with gr.Accordion("Detailed Breakdown", open=False):
        detail_output = gr.Textbox(
            label="Full Analysis",
            lines=20,
            interactive=False,
            show_copy_button=True,
        )

    # Wire up events
    classify_btn.click(
        fn=classify_image,
        inputs=[image_input],
        outputs=[result_display, confidence_label, detail_output],
    )

    # Also classify on image upload (auto-classify)
    image_input.change(
        fn=classify_image,
        inputs=[image_input],
        outputs=[result_display, confidence_label, detail_output],
    )

    # Examples
    examples = build_examples_section()
    if examples:
        gr.Examples(
            examples=examples,
            inputs=[image_input],
            label="Example Images",
        )

    gr.Markdown(
        """
        ---
        <div style="text-align:center; color:#888; font-size:12px;">
        UniBin — Built for HackLDN 🇬🇧 | CLIP zero-shot classification |
        Model: <code>openai/clip-vit-base-patch32</code>
        </div>
        """
    )


if __name__ == "__main__":
    demo.launch(
        server_port=GRADIO_SERVER_PORT,
        share=GRADIO_SHARE,
        inbrowser=True,
    )
