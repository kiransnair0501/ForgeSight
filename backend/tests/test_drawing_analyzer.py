from __future__ import annotations

from types import SimpleNamespace

import cv2
import numpy as np
import pytest

import app.services.drawing_analyzer as drawing_analyzer
from app.services.drawing_analyzer import (
    _deduplicate_ocr_observations,
    _dimension_candidates,
    _geometry_primitives,
    _ocr_regions,
    _reread_bare_fits,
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


def test_dimension_candidates_preserve_complete_dimension_values() -> None:
    values = ["36+0.020/0", "⌀75H7", "Ø8j7", "2×Φ4", "R1/8", "10x90°", "M8-6H",
              "dk max=0.938", "0.478~0.52", '1 1/2"', "□12 H10", "60 inch", "(115)"]
    candidates = _dimension_candidates([_block(value, index) for index, value in enumerate(values)])

    assert [(item["kind"], item["value"]) for item in candidates] == [
        ("linear", "36+0.020/0"), ("diameter", "Ø75H7"), ("diameter", "Ø8j7"),
        ("hole_callout", "2xØ4"), ("radius", "R1/8"), ("angle", "10x90°"),
        ("thread", "M8-6H"), ("linear", "dk max=0.938"), ("linear", "0.478~0.52"),
        ("linear", '1 1/2"'), ("square", "□12 H10"), ("linear", "60 inch"),
        ("numeric_callout", "(115)"),
    ]


def test_dimension_candidates_do_not_mine_numbers_from_metadata() -> None:
    values = ["ANSI B18.1.2-1972", "ASME/ANSI B18.1", "Sheet 1 of 4", "Rev R5",
              "Drawing ID 280-123", "2024-11-18", "Allowed range 20 to 30", "B14", "4.5.1"]
    assert _dimension_candidates([_block(value, index) for index, value in enumerate(values)]) == []


def test_ocr_deduplication_does_not_confuse_hole_and_shaft_fit_case() -> None:
    observations = [_block("Ø75H7"), _block("φ75h7", 2)]

    assert [block["text"] for block in _deduplicate_ocr_observations(observations)] == ["Ø75H7", "φ75h7"]


@pytest.mark.parametrize("vertical", [False, True])
def test_stacked_tolerance_requires_all_three_positioned_fragments(vertical) -> None:
    def positioned(text, index, bounds):
        x1, y1, x2, y2 = bounds
        points = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
        return {**_block(text, index), "polygon": [[y, 160 - x] if vertical else [x, y] for x, y in points]}

    nominal = positioned("36", 1, (15, 22, 58, 62))
    upper = positioned("+0.020", 2, (52, 10, 142, 45))
    lower = positioned("0", 3, (57, 36, 85, 64))
    found = _dimension_candidates([nominal, upper, lower])
    assert [(item["value"], item.get("component_ocr_ids")) for item in found] == [
        ("36+0.020/0", ["ocr-1", "ocr-2", "ocr-3"]),
    ]
    assert all(item["value"] != "36+0.020/0" for item in _dimension_candidates([nominal, upper]))
    assert all(item["value"] != "36+0.020/0" for item in _dimension_candidates([
        nominal, upper, positioned("0", 3, (116, 36, 144, 64)),
    ]))
    assert all(not item.get("component_ocr_ids") for item in _dimension_candidates([
        nominal, upper, lower, {**nominal, "id": "ocr-4", "text": "38"},
    ]))


@pytest.mark.parametrize("second,expected", [("ø75H7", True), ("ø75h7", False), ("75H7", False)])
def test_fit_reread_requires_agreement_and_does_not_overwrite_baseline(second, expected) -> None:
    class FakeEngine:
        responses = iter(["φ75H7", second])
        reset = False

        def __call__(self, _image, *, use_det, use_cls):
            assert not use_det and not use_cls
            return SimpleNamespace(txts=[next(self.responses)], scores=[0.91])

        def update_params(self, *, use_det, use_cls):
            self.reset = use_det and use_cls

    engine = FakeEngine()
    original = _block("75H7")
    output = _reread_bare_fits(engine, np.full((80, 100), 255, np.uint8), [original])
    assert bool(output) == expected
    if expected:
        assert output[0]["text"] == "φ75H7"
    assert original["text"] == "75H7"
    assert engine.reset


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
