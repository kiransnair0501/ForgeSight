from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from app.services.drawing_analyzer import DrawingAnalyzer


def normalize(text: str) -> str:
    value = unicodedata.normalize("NFKC", text).lower()
    value = value.replace("φ", "ø").replace("Φ", "ø").replace("⌀", "ø").replace("Ø", "ø")
    value = value.replace("×", "x").replace("−", "-")
    return re.sub(r"[^a-z0-9ø.]+", "", value)


def main() -> None:
    parser = argparse.ArgumentParser(description="Score exact OCR token matches against a labeled drawing page.")
    parser.add_argument("--image", required=True, type=Path, help="Processed or source raster drawing image")
    parser.add_argument("--ocr-image", type=Path, help="Optional aligned CLAHE-enhanced grayscale companion")
    parser.add_argument(
        "--labels", type=Path,
        default=Path(__file__).parents[1] / "tests/fixtures/ground_truth/mechvqa_00de070927ef7d48.json",
    )
    args = parser.parse_args()
    labels = json.loads(args.labels.read_text(encoding="utf-8"))
    expected = labels["expected_visible_callouts"]
    result = DrawingAnalyzer().analyze(args.image, args.ocr_image)
    predictions = [block["text"] for block in result["ocr_blocks"]]
    expected_keys = {normalize(item): item for item in expected}
    prediction_keys = [normalize(item) for item in predictions]
    matched = {key for key in expected_keys if key in prediction_keys}
    exact_hits = sum(key in expected_keys for key in prediction_keys)
    report = {
        "image": str(args.image),
        "labels": str(args.labels),
        "expected_callouts": len(expected),
        "ocr_regions": len(predictions),
        "exact_callouts_found": len(matched),
        "exact_recall": round(len(matched) / len(expected), 4) if expected else 0,
        "exact_precision": round(exact_hits / len(predictions), 4) if predictions else 0,
        "matched": [expected_keys[key] for key in sorted(matched)],
        "missed": [value for key, value in expected_keys.items() if key not in matched],
        "unmatched_ocr": [value for value in predictions if normalize(value) not in expected_keys],
        "dimension_candidate_count": len(result["dimension_candidates"]),
        "geometry_primitive_count": len(result["geometry_primitives"]),
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
