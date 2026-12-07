from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.database.session import reset_database_state
from app.main import create_app


ROOT = Path(__file__).parents[2]
MANIFEST = ROOT / "test-fixtures/public-engineering-drawings/ground_truth.json"
_SYMBOLS = str.maketrans({
    "φ": "ø", "Φ": "ø", "⌀": "ø", "Ø": "ø", "ø": "ø",
    "×": "x", "−": "-", "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-",
    "º": "°", "±": "+/-",
})


def normalize_callout(text: str) -> str:
    value = unicodedata.normalize("NFKC", text).lower().translate(_SYMBOLS)
    value = re.sub(r"(?<=\d),(?=\d)", ".", value)
    return re.sub(r"\s+", "", value)


def _temporary_api_environment(temp_root: Path) -> dict[str, str | None]:
    values = {
        "DATABASE_URL": f"sqlite:///{temp_root / 'benchmark.db'}",
        "UPLOAD_STORAGE_ROOT": str(temp_root / "uploads"),
        "THUMBNAIL_STORAGE_ROOT": str(temp_root / "thumbnails"),
        "PROCESSED_STORAGE_ROOT": str(temp_root / "processed"),
        "MAX_UPLOAD_MB": "100",
    }
    previous = {key: os.environ.get(key) for key in values}
    os.environ.update(values)
    get_settings.cache_clear()
    reset_database_state()
    return previous


def _restore_environment(previous: dict[str, str | None]) -> None:
    for key, value in previous.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value
    get_settings.cache_clear()
    reset_database_state()


def evaluate(manifest_path: Path, selected_samples: set[str] | None = None) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if selected_samples:
        manifest["samples"] = [sample for sample in manifest["samples"] if sample["image"] in selected_samples]
        missing = selected_samples - {sample["image"] for sample in manifest["samples"]}
        if missing:
            raise ValueError(f"Unknown benchmark image(s): {', '.join(sorted(missing))}")
    dataset_dir = manifest_path.parent
    samples: list[dict] = []
    with tempfile.TemporaryDirectory(prefix="forgesight-benchmark-") as temporary:
        previous = _temporary_api_environment(Path(temporary))
        try:
            with TestClient(create_app()) as client:
                for sample in manifest["samples"]:
                    image_path = dataset_dir / sample["image"]
                    print(f"Analyzing {image_path.name}...", flush=True)
                    source_hash = hashlib.sha256(image_path.read_bytes()).hexdigest()
                    expected_prefix = image_path.stem.removeprefix("mechvqa_val_")
                    if not source_hash.startswith(expected_prefix):
                        raise ValueError(f"Source image hash does not match its fixture name: {image_path.name}")
                    media_type = "image/png" if image_path.suffix.lower() == ".png" else "image/jpeg"
                    with image_path.open("rb") as source:
                        upload = client.post(
                            "/api/v1/uploads",
                            files={"file": (image_path.name, source, media_type)},
                        )
                    upload.raise_for_status()
                    drawing_id = upload.json()["id"]
                    response = client.post(f"/api/v1/drawings/{drawing_id}/analysis")
                    response.raise_for_status()
                    page = response.json()["pages"][0]
                    predictions = [block["text"] for block in page["ocr_blocks"]]
                    prediction_keys = {normalize_callout(text) for text in predictions}
                    expected = sample["expected_visible_callouts"]
                    matched = [text for text in expected if normalize_callout(text) in prediction_keys]
                    missed = [text for text in expected if normalize_callout(text) not in prediction_keys]
                    assembled_keys = {
                        normalize_callout(candidate["value"])
                        for candidate in page["dimension_candidates"] if candidate.get("component_ocr_ids")
                    }
                    recovered = [text for text in missed if normalize_callout(text) in assembled_keys]
                    prefixes = tuple(sample.get("known_non_dimension_prefixes", ()))
                    samples.append({
                        "image": image_path.name,
                        "source_sha256": source_hash,
                        "pipeline_version": page["pipeline_version"],
                        "dimensions_px": [page["image_width"], page["image_height"]],
                        "expected_callouts": len(expected),
                        "exact_callouts_found": len(matched),
                        "exact_recall": round(len(matched) / len(expected), 4) if expected else 0,
                        "ocr_regions": len(predictions),
                        "dimension_candidates": len(page["dimension_candidates"]),
                        "geometry_primitives": len(page["geometry_primitives"]),
                        "matched": matched,
                        "missed": missed,
                        "recovered_by_layout": recovered,
                        "known_metadata_ocr_regions": sum(text.startswith(prefixes) for text in predictions),
                        "known_metadata_candidates": sum(
                            candidate["raw_text"].startswith(prefixes) for candidate in page["dimension_candidates"]
                        ),
                    })
        finally:
            _restore_environment(previous)

    expected_total = sum(sample["expected_callouts"] for sample in samples)
    matched_total = sum(sample["exact_callouts_found"] for sample in samples)
    layout_total = sum(len(sample["recovered_by_layout"]) for sample in samples)
    return {
        "dataset": manifest["dataset"],
        "source": manifest["source"],
        "label_scope": manifest["annotation_method"],
        "images": len(samples),
        "expected_callouts": expected_total,
        "exact_callouts_found": matched_total,
        "micro_exact_recall": round(matched_total / expected_total, 4) if expected_total else 0,
        "additional_callouts_recovered_by_layout": layout_total,
        "ocr_or_layout_exact_callouts_found": matched_total + layout_total,
        "ocr_or_layout_exact_recall": round((matched_total + layout_total) / expected_total, 4) if expected_total else 0,
        "samples": samples,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the upload, preprocessing, OCR, and geometry pipeline on the public drawing set."
    )
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/benchmarks/public-mechvqa-current.json")
    parser.add_argument("--sample", action="append", help="Run only this fixture filename; may be repeated")
    args = parser.parse_args()
    report = evaluate(args.manifest.resolve(), set(args.sample) if args.sample else None)
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"Report written to {output}")


if __name__ == "__main__":
    main()
