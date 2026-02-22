"""
Single-image waste classification using CLIP zero-shot inference.
================================================================

Compartment names are fetched dynamically from the UniBin dashboard
data source — nothing is hardcoded.

Usage:
    python predict.py image.jpg
    python predict.py image.jpg --top-k 3
    python predict.py image.jpg --json
    python predict.py path/to/folder/ --batch
"""

import argparse
import json
import os
import sys
from pathlib import Path

from classifier import WasteClassifier


def predict_single(
    classifier: WasteClassifier, image_path: str, top_k: int = 4
) -> dict:
    """Classify a single image and return results dict."""
    result = classifier.predict(image_path)
    bin_names = classifier.bin_names

    # Sort bins by score descending
    ranked = sorted(result["scores"].items(), key=lambda x: x[1], reverse=True)[:top_k]

    return {
        "file": os.path.basename(image_path),
        "bin_id": result["bin_id"] + 1,  # 1-indexed for user output
        "bin_name": result["bin_name"],
        "confidence": round(result["confidence"], 4),
        "all_scores": [
            {
                "bin_id": bid + 1,
                "bin_name": bin_names.get(bid, f"bin_{bid}"),
                "score": round(s, 4),
            }
            for bid, s in ranked
        ],
    }


def print_result(result: dict, use_json: bool = False) -> None:
    """Pretty-print or JSON-print a single prediction result."""
    if use_json:
        print(json.dumps(result, indent=2))
        return

    print(f"\n{'─' * 50}")
    print(f"  File       : {result['file']}")
    print(f"  Prediction : Bin {result['bin_id']} — {result['bin_name']}")
    print(f"  Confidence : {result['confidence']:.1%}")
    print(f"{'─' * 50}")
    print("  All scores:")
    for entry in result["all_scores"]:
        bar_len = int(entry["score"] * 30)
        bar = "█" * bar_len + "░" * (30 - bar_len)
        marker = " ◄" if entry["bin_id"] == result["bin_id"] else ""
        print(
            f"    Bin {entry['bin_id']} ({entry['bin_name']:<20s}) {bar} {entry['score']:.1%}{marker}"
        )
    print()


def main():
    parser = argparse.ArgumentParser(
        description="Waste classification — predict which compartment an item belongs to.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Compartment names are loaded dynamically from the UniBin dashboard.
Run without arguments to see the current compartments.

Examples:
  python predict.py photo.jpg
  python predict.py photo.jpg --json
  python predict.py ./images/ --batch
        """,
    )
    parser.add_argument(
        "path",
        nargs="?",
        default=None,
        help="Path to an image file or a folder (with --batch)",
    )
    parser.add_argument(
        "--batch", action="store_true", help="Classify all images in a folder"
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=4,
        help="Number of top predictions to show (default: 4)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="use_json",
        help="Output results as JSON",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="HuggingFace CLIP model name (default: from config.py)",
    )
    parser.add_argument(
        "--device",
        type=str,
        default=None,
        help="Device: 'cuda', 'cpu', or 'auto'",
    )

    args = parser.parse_args()

    # Initialise classifier
    print("Loading CLIP model...")
    kwargs = {}
    if args.model:
        kwargs["model_name"] = args.model
    if args.device:
        kwargs["device"] = args.device

    classifier = WasteClassifier(**kwargs)
    print(f"Model loaded on {classifier.device}.")

    # Show compartments
    bin_names = classifier.bin_names
    print(f"Compartments ({len(bin_names)}):")
    for bid in sorted(bin_names):
        print(f"  {bid + 1} = {bin_names[bid]}")
    print()

    # If no path given, just show compartments and exit
    if args.path is None:
        print("Pass an image path to classify. Use --help for usage.")
        return

    target = Path(args.path)

    # Collect image paths
    image_extensions = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tiff", ".tif"}

    if args.batch:
        if not target.is_dir():
            print(
                f"Error: '{target}' is not a directory. Use --batch with a folder path.",
                file=sys.stderr,
            )
            sys.exit(1)
        image_paths = sorted(
            p for p in target.iterdir() if p.suffix.lower() in image_extensions
        )
        if not image_paths:
            print(f"Error: No images found in '{target}'.", file=sys.stderr)
            sys.exit(1)
        print(f"Found {len(image_paths)} images in '{target}'.")
    else:
        if not target.is_file():
            print(f"Error: '{target}' is not a file.", file=sys.stderr)
            sys.exit(1)
        if target.suffix.lower() not in image_extensions:
            print(
                f"Warning: '{target}' may not be a supported image format.",
                file=sys.stderr,
            )
        image_paths = [target]

    # Run predictions
    results = []
    for img_path in image_paths:
        try:
            result = predict_single(classifier, str(img_path), top_k=args.top_k)
            results.append(result)
            if not args.use_json:
                print_result(result, use_json=False)
        except Exception as exc:
            print(f"Error processing '{img_path}': {exc}", file=sys.stderr)

    # If JSON mode, print all results at once (array for batch, object for single)
    if args.use_json:
        if args.batch:
            print(json.dumps(results, indent=2))
        elif results:
            print(json.dumps(results[0], indent=2))

    # Summary for batch mode
    if args.batch and not args.use_json and len(results) > 1:
        print(f"\n{'═' * 50}")
        print(f"  BATCH SUMMARY — {len(results)} images classified")
        print(f"{'═' * 50}")
        counts: dict[int, int] = {}
        for r in results:
            bid = r["bin_id"]
            counts[bid] = counts.get(bid, 0) + 1
        for bid in sorted(counts):
            name = bin_names.get(bid - 1, "?")
            pct = counts[bid] / len(results) * 100
            print(f"  Bin {bid} ({name:<20s}): {counts[bid]:>4d} images ({pct:.1f}%)")
        print()


if __name__ == "__main__":
    main()
