from __future__ import annotations

from types import SimpleNamespace

import cv2
import numpy as np

import app.services.drawing_analyzer as drawing_analyzer
from app.services.drawing_analyzer import (
    _deduplicate_ocr_observations,
    _dimension_candidates,
    _geometry_primitives,
    _ocr_regions,
)


def _block(text: str, index: int = 1) -> dict:
    return {
        "id": f"ocr-{index}", "text": text, "confidence": 0.92,
        "polygon": [[10.0, 10.0], [80.0, 10.0], [80.0, 30.0], [10.0, 30.0]],
    }


def test_dimension_candidates_keep_raw_text_and_classify_common_callouts() -> None:
    blocks = [
        _block("3-Φ10.5", 1), _block("R5", 2), _block("90°", 3),
        _block("M6 x 1", 4), _block("50 ±0.1 mm", 5), _block("115", 6),
        _block("□12 H10", 7),
    ]

    candidates = _dimension_candidates(blocks)

    assert [(candidate["kind"], candidate["value"]) for candidate in candidates] == [
        ("hole_callout", "3-Ø10.5"), ("radius", "R5"), ("angle", "90°"),
        ("thread", "M6 x 1"), ("linear", "50 ±0.1 mm"), ("numeric_callout", "115"),
        ("square", "□12 H10"),
    ]
    assert all(candidate["unit"] is None for candidate in candidates)
    assert candidates[0]["raw_text"] == "3-Φ10.5"


def test_geometry_detects_linework_and_holes_without_scale_inference() -> None:
    image = np.full((400, 600), 255, dtype=np.uint8)
    cv2.rectangle(image, (40, 40), (560, 360), 0, 3)
    cv2.circle(image, (300, 200), 25, 0, 3)

    primitives = _geometry_primitives(image)

    assert any(primitive["kind"] == "line" for primitive in primitives)
    assert any(primitive["kind"] == "circle" for primitive in primitives)
    assert all(primitive["confidence"] <= 1 for primitive in primitives)


def test_ocr_deduplication_preserves_conflicting_overlapping_readings() -> None:
    polygon = [[10.0, 10.0], [80.0, 10.0], [80.0, 30.0], [10.0, 30.0]]
    observations = [
        {"text": "□2H10", "confidence": 0.91, "polygon": polygon},
        {"text": "□12H10", "confidence": 0.86, "polygon": polygon},
        {"text": "□12 H10", "confidence": 0.80, "polygon": polygon},
    ]

    result = _deduplicate_ocr_observations(observations)

    assert [item["text"] for item in result] == ["□2H10", "□12H10"]


def test_ocr_deduplication_collapses_symbol_equivalent_repeats() -> None:
    polygon = [[10.0, 10.0], [80.0, 10.0], [80.0, 30.0], [10.0, 30.0]]
    observations = [
        {"text": "Ø12 × 1,5", "confidence": 0.88, "polygon": polygon},
        {"text": "φ12x1.5", "confidence": 0.95, "polygon": polygon},
    ]

    result = _deduplicate_ocr_observations(observations)

    assert len(result) == 1
    assert result[0]["text"] == "φ12x1.5"


def test_ocr_runs_one_additional_full_page_binary_pass(monkeypatch) -> None:
    class FakeEngine:
        def __init__(self) -> None:
            self.shapes = []

        def __call__(self, image):
            self.shapes.append(image.shape[:2])
            return SimpleNamespace(
                txts=["Ø10"],
                boxes=[np.array([[10, 10], [30, 10], [30, 20], [10, 20]], dtype=np.float32)],
                scores=[0.9],
            )

    engine = FakeEngine()
    monkeypatch.setattr(drawing_analyzer, "_get_engine", lambda: engine)
    clahe = np.full((80, 100), 255, dtype=np.uint8)
    binary = np.full((80, 100), 255, dtype=np.uint8)

    blocks = _ocr_regions(clahe, binary)

    assert len(engine.shapes) == 11
    assert any(block["text"] == "Ø10" for block in blocks)
