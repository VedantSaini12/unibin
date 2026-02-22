"""
Waste Classifier — HuggingFace CLIP Zero-Shot
===============================================
Core classifier that uses OpenAI CLIP (via HuggingFace transformers) to
classify waste images into bins with zero training required.

Compartment names and prompts are fetched dynamically from the UniBin
dashboard data source (mock_data / esp32_client) via compartments.py.
If the user renames compartments in the UI, the classifier picks them up
on next init — nothing is hardcoded.

Usage:
    from classifier import WasteClassifier
    clf = WasteClassifier()
    result = clf.predict("path/to/image.jpg")
    print(result)
    # {"bin_id": 0, "bin_name": "Paper", "confidence": 0.82, "scores": {...}}
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Union

import numpy as np
import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

from compartments import (
    fetch_compartments,
    get_bin_names,
    get_bin_prompts,
)
from config import (
    CLIP_MODEL_NAME,
    CONFIDENCE_THRESHOLD,
    DEVICE,
)


class WasteClassifier:
    """Zero-shot waste classifier powered by CLIP.

    The classifier works by:
    1. Fetching compartment definitions from the UI data source.
    2. Encoding the input image with CLIP's vision encoder.
    3. Encoding all text prompts (multiple per bin) with CLIP's text encoder.
    4. Computing cosine similarities between the image and every text prompt.
    5. Aggregating per-bin scores (mean of top-k prompt similarities).
    6. Returning the bin with the highest aggregated score.
    """

    def __init__(
        self,
        model_name: str = CLIP_MODEL_NAME,
        device: str = DEVICE,
        top_k_prompts: int = 5,
    ) -> None:
        """Initialise the classifier.

        Parameters
        ----------
        model_name : str
            HuggingFace model identifier for CLIP.
        device : str
            "auto" to auto-detect, or "cuda" / "cpu" explicitly.
        top_k_prompts : int
            Number of top-scoring prompts per bin to average for the
            final bin score. This reduces noise from weaker prompts.
        """
        self.model_name = model_name
        self.top_k = top_k_prompts

        # ── Resolve device ──────────────────────────────────────────────
        if device == "auto":
            self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        else:
            self.device = torch.device(device)

        # ── Fetch compartments dynamically from UI data source ──────────
        print("[WasteClassifier] Fetching compartments from UI data source...")
        self._compartments = fetch_compartments()
        self._bin_names: dict[int, str] = get_bin_names(self._compartments)
        self._bin_prompts: dict[int, list[str]] = get_bin_prompts(self._compartments)

        names_str = ", ".join(
            f"{idx + 1}={name}" for idx, name in sorted(self._bin_names.items())
        )
        print(f"[WasteClassifier] Compartments: {names_str}")

        # ── Load CLIP model & processor ─────────────────────────────────
        print(f"[WasteClassifier] Loading {model_name} on {self.device} ...")
        t0 = time.time()

        self.processor: CLIPProcessor = CLIPProcessor.from_pretrained(model_name)
        self.model: CLIPModel = CLIPModel.from_pretrained(model_name).to(self.device)
        self.model.eval()

        elapsed = time.time() - t0
        print(f"[WasteClassifier] Model loaded in {elapsed:.1f}s")

        # ── Pre-compute text embeddings for all prompts ─────────────────
        self._bin_ids: list[int] = sorted(self._bin_prompts.keys())
        self._all_prompts: list[str] = []
        self._prompt_to_bin: list[int] = []
        for bin_id in self._bin_ids:
            for prompt in self._bin_prompts[bin_id]:
                self._all_prompts.append(prompt)
                self._prompt_to_bin.append(bin_id)

        self._text_embeds = self._encode_texts(self._all_prompts)
        self._prompt_to_bin_t = torch.tensor(self._prompt_to_bin, device=self.device)
        print(
            f"[WasteClassifier] Encoded {len(self._all_prompts)} prompts "
            f"across {len(self._bin_ids)} compartments"
        )

    # ── Compartment reload ──────────────────────────────────────────────

    def reload_compartments(self) -> bool:
        """Re-fetch compartments from the UI data source and re-encode prompts.

        This picks up any changes made in the Streamlit compartment editor
        (.compartment_overrides.json) WITHOUT reloading the heavy CLIP model.

        Returns True if compartments actually changed, False if identical.
        """
        new_compartments = fetch_compartments()
        new_names: dict[int, str] = get_bin_names(new_compartments)

        # Check if anything actually changed
        if new_names == self._bin_names:
            return False

        old_names_str = ", ".join(
            f"{idx + 1}={name}" for idx, name in sorted(self._bin_names.items())
        )
        new_names_str = ", ".join(
            f"{idx + 1}={name}" for idx, name in sorted(new_names.items())
        )
        print(
            f"[WasteClassifier] Compartments changed!\n"
            f"  Old: {old_names_str}\n"
            f"  New: {new_names_str}",
            file=__import__("sys").stderr,
        )

        self._compartments = new_compartments
        self._bin_names = new_names
        self._bin_prompts = get_bin_prompts(new_compartments)

        # Rebuild prompt index and re-encode text embeddings
        self._bin_ids = sorted(self._bin_prompts.keys())
        self._all_prompts = []
        self._prompt_to_bin = []
        for bin_id in self._bin_ids:
            for prompt in self._bin_prompts[bin_id]:
                self._all_prompts.append(prompt)
                self._prompt_to_bin.append(bin_id)

        self._text_embeds = self._encode_texts(self._all_prompts)
        self._prompt_to_bin_t = torch.tensor(self._prompt_to_bin, device=self.device)

        print(
            f"[WasteClassifier] Re-encoded {len(self._all_prompts)} prompts "
            f"across {len(self._bin_ids)} compartments",
            file=__import__("sys").stderr,
        )
        return True

    # ── Internal helpers ────────────────────────────────────────────────

    @staticmethod
    def _to_tensor(output) -> torch.Tensor:
        """Extract a plain tensor from a model output.

        transformers >=5.x may return a ``BaseModelOutputWithPooling``
        instead of a raw tensor from ``get_text_features`` /
        ``get_image_features``.  This helper handles both cases.
        """
        if isinstance(output, torch.Tensor):
            return output
        # BaseModelOutputWithPooling – try common attributes
        if hasattr(output, "pooler_output") and output.pooler_output is not None:
            return output.pooler_output
        if hasattr(output, "last_hidden_state"):
            return output.last_hidden_state.mean(dim=1)
        if hasattr(output, "text_embeds"):
            return output.text_embeds
        if hasattr(output, "image_embeds"):
            return output.image_embeds
        raise TypeError(
            f"Cannot extract tensor from {type(output)}. "
            f"Available keys: {list(output.keys()) if hasattr(output, 'keys') else 'N/A'}"
        )

    @torch.no_grad()
    def _encode_texts(self, texts: list[str]) -> torch.Tensor:
        """Encode a list of text strings and return L2-normalised embeddings."""
        inputs = self.processor(
            text=texts,
            return_tensors="pt",
            padding=True,
            truncation=True,
        ).to(self.device)
        raw = self.model.get_text_features(**inputs)
        embeds = self._to_tensor(raw)
        embeds = embeds / embeds.norm(dim=-1, keepdim=True)
        return embeds

    @torch.no_grad()
    def _encode_image(self, image: Image.Image) -> torch.Tensor:
        """Encode a PIL image and return L2-normalised embedding."""
        inputs = self.processor(
            images=image,
            return_tensors="pt",
        ).to(self.device)
        raw = self.model.get_image_features(**inputs)
        embeds = self._to_tensor(raw)
        embeds = embeds / embeds.norm(dim=-1, keepdim=True)
        return embeds

    def _aggregate_scores(self, similarities: torch.Tensor) -> dict[int, float]:
        """Aggregate per-prompt similarities into per-bin scores.

        For each bin, takes the mean of the top-k highest prompt
        similarities. This makes the score robust: strong prompts
        dominate while weak ones are ignored.
        """
        scores: dict[int, float] = {}
        for bin_id in self._bin_ids:
            mask = self._prompt_to_bin_t == bin_id
            bin_sims = similarities[mask]
            k = min(self.top_k, len(bin_sims))
            topk_vals = bin_sims.topk(k).values
            scores[bin_id] = topk_vals.mean().item()
        return scores

    # ── Public API ──────────────────────────────────────────────────────

    @property
    def bin_names(self) -> dict[int, str]:
        """Return the current {bin_id: name} mapping (fetched from UI)."""
        return dict(self._bin_names)

    @property
    def num_bins(self) -> int:
        """Return the number of compartments."""
        return len(self._bin_ids)

    def predict(self, image: Union[str, Path, Image.Image, np.ndarray]) -> dict:
        """Classify a waste image into one of the dynamically-loaded bins.

        Parameters
        ----------
        image : str | Path | PIL.Image | np.ndarray
            The input image. Accepts a file path, a PIL Image, or a
            NumPy array (BGR from OpenCV or RGB).

        Returns
        -------
        dict with keys:
            bin_id        : int    — 0..N-1 (internal)
            bin_name      : str    — compartment name from the UI
            confidence    : float  — softmax probability for top bin (0..1)
            scores        : dict   — {bin_id: probability} for all bins
            raw_scores    : dict   — {bin_id: CLIP similarity} pre-softmax
            prompt_scores : dict   — {bin_id: [(prompt, score), ...]} detailed
        """
        # ── Normalise input to PIL Image ────────────────────────────────
        if isinstance(image, (str, Path)):
            pil_img = Image.open(str(image)).convert("RGB")
        elif isinstance(image, np.ndarray):
            # Assume BGR (OpenCV default) -> convert to RGB
            if image.ndim == 3 and image.shape[2] == 3:
                rgb = image[:, :, ::-1]
            else:
                rgb = image
            pil_img = Image.fromarray(rgb.astype(np.uint8)).convert("RGB")
        elif isinstance(image, Image.Image):
            pil_img = image.convert("RGB")
        else:
            raise TypeError(
                f"Unsupported image type: {type(image)}. "
                "Expected str, Path, PIL.Image, or np.ndarray."
            )

        # ── Encode image ────────────────────────────────────────────────
        img_embed = self._encode_image(pil_img)  # (1, D)

        # ── Compute cosine similarities with all text prompts ───────────
        similarities = (img_embed @ self._text_embeds.T).squeeze(0)  # (N,)

        # ── Aggregate to per-bin scores ─────────────────────────────────
        bin_scores = self._aggregate_scores(similarities)

        # ── Softmax over bin scores for calibrated probabilities ────────
        score_tensor = torch.tensor(
            [bin_scores[b] for b in self._bin_ids], device=self.device
        )
        # Scale up logits (CLIP similarities are small) for sharper softmax
        temperature = 0.01
        probs = torch.softmax(score_tensor / temperature, dim=0)
        prob_dict = {bid: probs[i].item() for i, bid in enumerate(self._bin_ids)}

        # ── Pick winning bin ────────────────────────────────────────────
        best_bin = max(bin_scores, key=bin_scores.get)  # type: ignore[arg-type]
        best_confidence = prob_dict[best_bin]

        # ── Build detailed prompt scores ────────────────────────────────
        prompt_detail: dict[int, list[tuple[str, float]]] = {
            b: [] for b in self._bin_ids
        }
        for idx, (prompt, bin_id) in enumerate(
            zip(self._all_prompts, self._prompt_to_bin)
        ):
            prompt_detail[bin_id].append((prompt, similarities[idx].item()))
        # Sort each bin's prompts by score descending
        for b in prompt_detail:
            prompt_detail[b].sort(key=lambda x: x[1], reverse=True)

        return {
            "bin_id": best_bin,
            "bin_name": self._bin_names[best_bin],
            "confidence": best_confidence,
            "scores": prob_dict,
            "raw_scores": bin_scores,
            "prompt_scores": prompt_detail,
        }

    def predict_top(
        self, image: Union[str, Path, Image.Image, np.ndarray]
    ) -> tuple[int, str, float]:
        """Convenience method — returns (bin_id, bin_name, confidence)."""
        result = self.predict(image)
        return result["bin_id"], result["bin_name"], result["confidence"]

    def is_confident(self, result: dict) -> bool:
        """Check if the prediction meets the confidence threshold."""
        return result["confidence"] >= CONFIDENCE_THRESHOLD

    def format_result(self, result: dict, verbose: bool = False) -> str:
        """Pretty-format a prediction result for display."""
        lines = [
            f"Bin #{result['bin_id']}: {result['bin_name'].upper()}",
            f"   Confidence: {result['confidence']:.1%}",
        ]
        if verbose:
            lines.append("   All bin probabilities:")
            for bid in sorted(result["scores"]):
                name = self._bin_names.get(bid, f"bin_{bid}")
                prob = result["scores"][bid]
                bar = "#" * int(prob * 30)
                marker = " <" if bid == result["bin_id"] else ""
                lines.append(f"     [{bid}] {name:<20s} {prob:6.1%} {bar}{marker}")
            lines.append("   Top prompts for predicted bin:")
            top_prompts = result["prompt_scores"][result["bin_id"]][:5]
            for prompt, score in top_prompts:
                lines.append(f"     {score:.4f}  {prompt}")
        return "\n".join(lines)


# ── Quick test ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys

    clf = WasteClassifier()

    if len(sys.argv) > 1:
        image_path = sys.argv[1]
        result = clf.predict(image_path)
        print(clf.format_result(result, verbose=True))
    else:
        print("[WasteClassifier] Ready. Pass an image path as argument.")
        print("  Usage: python classifier.py <image_path>")
        print(f"  Compartments loaded: {clf.bin_names}")
