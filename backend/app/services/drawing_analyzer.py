from __future__ import annotations

import re
import threading
import unicodedata
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from rapidocr import RapidOCR

from app.core.config import desktop_compute_threads
from app.services.tolerance_layout import stacked_tolerances


ANALYSIS_VERSION = "rapidocr-3.10-clahe-binary-opencv-primitives-v5"
_engine: RapidOCR | None = None
_engine_lock = threading.Lock()

_DECIMAL = r"(?:\d+(?:[.,]\d+)?|[.,]\d+)"
_SIZE = rf"(?:\d+\s+\d+/\d+|\d+\s*/\s*\d+|{_DECIMAL})"
_COUNT = r"(?:\d+\s*[xX-]\s*)"
_UNIT = r'(?:mm|cm|in(?:ch(?:es)?)?|")'
_TOLERANCE = rf"(?:\s*(?:±|\+/-)\s*{_DECIMAL}|\s*[+-]\s*{_DECIMAL}\s*/\s*(?:[+-]\s*{_DECIMAL}|0(?:[.,]0+)?))"
_FIT = r"(?:\s*[A-Za-z]{1,2}\s*\d{1,2})"
_DIMENSION = rf"{_SIZE}(?:{_TOLERANCE}|{_FIT})?(?:\s*{_UNIT})?"
_SUFFIX = r"(?:\s+(?:TYP|REF|THRU(?:\s+ALL)?|MAX|MIN)\.?)?"
_SIMPLE_NUMBER = re.compile(_SIZE)
_BARE_FIT = re.compile(rf"{_DECIMAL}{_FIT}")
_CALL_OUTS = tuple((kind, re.compile(pattern + _SUFFIX, re.I)) for kind, pattern in (
    ("hole_callout", rf"{_COUNT}(?:HOLES?\s*)?Ø\s*{_DIMENSION}"),
    ("diameter", rf"Ø\s*{_DIMENSION}"),
    ("radius", rf"R\s*{_DIMENSION}"),
    ("angle", rf"{_COUNT}?{_DECIMAL}(?:{_TOLERANCE})?\s*(?:°|deg)"),
    ("thread", rf"{_COUNT}?M\s*{_DECIMAL}(?:\s*x\s*{_DECIMAL})?(?:\s*-\s*\d[A-Za-z])?"),
    ("square", rf"□\s*{_DIMENSION}"),
    ("linear", rf"{_SIZE}\s*(?:~|–|to)\s*{_SIZE}(?:\s*{_UNIT})?"),
    ("linear", rf"[A-Za-z][A-Za-z0-9_]{{0,7}}\s+(?:min|max)\s*=\s*{_DIMENSION}"),
    ("linear", _DIMENSION),
))
_DIMENSION_SYMBOLS = str.maketrans({
    "\u2300": "\u00d8", "\u00f8": "\u00d8", "\u03c6": "\u00d8", "\u03a6": "\u00d8",
    "\u00d7": "x", "\u2212": "-", "\u2044": "/", "\u2033": '"',
})


def _get_engine() -> RapidOCR:
    global _engine
    if _engine is None:
        with _engine_lock:
            if _engine is None:
                threads = desktop_compute_threads()
                params = {
                    "EngineConfig.onnxruntime.intra_op_num_threads": threads,
                    "EngineConfig.onnxruntime.inter_op_num_threads": 1,
                } if threads is not None else None
                _engine = RapidOCR(params=params)
    return _engine


def _bounds(polygon: list[list[float]]) -> tuple[float, float, float, float]:
    xs = [point[0] for point in polygon]
    ys = [point[1] for point in polygon]
    return min(xs), min(ys), max(xs), max(ys)


def _overlap_ratio(first: list[list[float]], second: list[list[float]]) -> float:
    ax1, ay1, ax2, ay2 = _bounds(first)
    bx1, by1, bx2, by2 = _bounds(second)
    intersection = max(0.0, min(ax2, bx2) - max(ax1, bx1)) * max(0.0, min(ay2, by2) - max(ay1, by1))
    union = (ax2 - ax1) * (ay2 - ay1) + (bx2 - bx1) * (by2 - by1) - intersection
    return intersection / union if union > 0 else 0.0


def _ocr_text_key(text: str) -> str:
    value = unicodedata.normalize("NFKC", text).translate(_DIMENSION_SYMBOLS)
    value = re.sub(r"(?<=\d)\s*X\s*(?=[\dØM])", "x", value)
    value = re.sub(r"(?<=\d),(?=\d)", ".", value)
    return re.sub(r"\s+", "", value)


def _deduplicate_ocr_observations(observations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    observations.sort(key=lambda item: item["confidence"], reverse=True)
    unique: list[dict[str, Any]] = []
    by_text: dict[str, list[dict[str, Any]]] = {}
    for item in observations:
        if not item["text"] or not item["polygon"]:
            continue
        same_text = by_text.setdefault(_ocr_text_key(item["text"]), [])
        if any(_overlap_ratio(item["polygon"], previous["polygon"]) >= 0.42 for previous in same_text):
            continue
        same_text.append(item)
        unique.append(item)
    return unique


def _fit_crop(image: np.ndarray, polygon: list[list[float]], padding: float) -> np.ndarray | None:
    corners = np.asarray(polygon, dtype=np.float32)
    if corners.shape != (4, 2):
        return None
    if np.linalg.norm(corners[1] - corners[0]) < np.linalg.norm(corners[2] - corners[1]):
        corners = np.roll(corners, 1, axis=0)
    if corners[1, 0] - corners[0, 0] < -5:
        corners = np.roll(corners, 2, axis=0)
    width, height = (round(float(np.linalg.norm(corners[index] - corners[0]))) for index in (1, 3))
    if not (10 <= height <= 250 and height <= width <= 800):
        return None
    x, y = padding * height, padding * height * 0.18
    destination = np.float32([[x, y], [x + width, y], [x + width, y + height], [x, y + height]])
    matrix = cv2.getPerspectiveTransform(corners, destination)
    view = cv2.warpPerspective(image, matrix, (round(width + 2 * x), round(height + 2 * y)), borderValue=255)
    view = cv2.copyMakeBorder(view, 2, 2, 3, 3, cv2.BORDER_CONSTANT, value=255)
    return cv2.cvtColor(view, cv2.COLOR_GRAY2BGR)


def _reread_bare_fits(
    engine: RapidOCR, binary: np.ndarray, observations: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    targets = [
        (item, _ocr_text_key(item["text"]))
        for item in observations
        if item["confidence"] >= 0.85 and _BARE_FIT.fullmatch(item["text"])
    ]
    if not targets:
        return []
    by_key: dict[str, list[dict[str, Any]]] = {}
    for item in observations:
        by_key.setdefault(_ocr_text_key(item["text"]), []).append(item)
    alternatives = []
    tried = 0
    try:
        for item, key in targets:
            wanted = "Ø" + key
            if any(_overlap_ratio(item["polygon"], seen["polygon"]) >= 0.42 for seen in by_key.get(wanted, ())):
                continue
            crop = _fit_crop(binary, item["polygon"], 0)
            padded = _fit_crop(binary, item["polygon"], 0.23)
            if crop is None or padded is None:
                continue
            tried += 1
            reads = []
            for view in (crop, padded):
                result = engine(view, use_det=False, use_cls=False)
                if not result.txts or result.scores is None:
                    break
                value, score = str(result.txts[0]).strip(), float(result.scores[0])
                if score < 0.80 or _ocr_text_key(value) != wanted:
                    break
                reads.append((value, score))
            if len(reads) == 2:
                alternatives.append({**item, "text": reads[0][0], "confidence": min(score for _, score in reads)})
            if tried == 12:
                break
    finally:
        if tried:
            engine.update_params(use_det=True, use_cls=True)
    return alternatives


def _ocr_regions(image: np.ndarray, binary_image: np.ndarray | None = None) -> list[dict[str, Any]]:
    height, width = image.shape[:2]
    overlap_x, overlap_y = int(width * 0.06), int(height * 0.06)
    middle_x, middle_y = width // 2, height // 2
    regions = [
        (0, 0, width, height),
        (0, 0, middle_x + overlap_x, middle_y + overlap_y),
        (middle_x - overlap_x, 0, width, middle_y + overlap_y),
        (0, middle_y - overlap_y, middle_x + overlap_x, height),
        (middle_x - overlap_x, middle_y - overlap_y, width, height),
    ]
    engine = _get_engine()
    observations: list[dict[str, Any]] = []
    with _engine_lock:
        for x1, y1, x2, y2 in regions:
            crop = image[y1:y2, x1:x2]
            scale = min(1.6, max(1.0, 2400 / max(crop.shape[:2])))
            if scale > 1.0:
                crop = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
            for rotated in (False, True):
                view = cv2.rotate(crop, cv2.ROTATE_90_CLOCKWISE) if rotated else crop
                result = engine(view)
                texts = result.txts if result.txts is not None else ()
                boxes = result.boxes if result.boxes is not None else ()
                scores = result.scores if result.scores is not None else ()
                for text, box, score in zip(texts, boxes, scores):
                    polygon: list[list[float]] = []
                    for px, py in box:
                        rx, ry = float(px) / scale, float(py) / scale
                        if rotated:
                            rx, ry = ry, crop.shape[0] - rx
                        polygon.append([round(rx + x1, 2), round(ry + y1, 2)])
                    observations.append({"text": str(text).strip(), "confidence": float(score), "polygon": polygon})

        if binary_image is not None:
            binary_gray = (
                cv2.cvtColor(binary_image, cv2.COLOR_BGR2GRAY)
                if binary_image.ndim == 3
                else binary_image
            )
            if binary_gray.shape[:2] != (height, width):
                binary_gray = cv2.resize(binary_gray, (width, height), interpolation=cv2.INTER_AREA)
            scale = min(1.6, max(1.0, 2400 / max(binary_gray.shape[:2])))
            binary_view = (
                cv2.resize(binary_gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
                if scale > 1.0 else binary_gray
            )
            result = engine(binary_view)
            texts = result.txts if result.txts is not None else ()
            boxes = result.boxes if result.boxes is not None else ()
            scores = result.scores if result.scores is not None else ()
            for text, box, score in zip(texts, boxes, scores):
                polygon = [[round(float(px) / scale, 2), round(float(py) / scale, 2)] for px, py in box]
                observations.append({"text": str(text).strip(), "confidence": float(score), "polygon": polygon})

        unique = _deduplicate_ocr_observations(observations)
        if binary_image is not None:
            unique.extend(_reread_bare_fits(engine, binary_gray, unique))
    unique.sort(key=lambda item: (_bounds(item["polygon"])[1], _bounds(item["polygon"])[0]))
    return [dict(id=f"ocr-{index + 1}", **item) for index, item in enumerate(unique)]


def _dimension_candidates(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    readings = []
    for block in blocks:
        if block.get("review_status") == "rejected":
            continue
        raw = block["text"]
        if block.get("review_status") == "corrected":
            raw = block.get("reviewed_text") or raw
        raw = raw.strip()
        value = unicodedata.normalize("NFKC", raw.replace("\u00ba", "\u00b0")).translate(_DIMENSION_SYMBOLS)
        readings.append((block, value))
        text = value[1:-1].strip() if value.startswith("(") and value.endswith(")") else value
        # Match the entire block so drawing IDs, standards and notes cannot emit stray numbers.
        for kind, pattern in _CALL_OUTS:
            if not pattern.fullmatch(text):
                continue
            if kind == "linear" and _SIMPLE_NUMBER.fullmatch(text):
                kind = "numeric_callout"
            candidates.append({
                "id": f"{block['id']}-dim-1", "raw_text": raw, "kind": kind,
                "value": value, "unit": None, "confidence": block["confidence"],
                "polygon": block["polygon"],
            })
            break
    replacements = {}
    absorbed = set()
    for base, upper, lower in stacked_tolerances(readings):
        parts = [base, upper, lower]
        ids = [part.block["id"] for part in parts]
        x1, y1, x2, y2 = _bounds([point for part in parts for point in part.block["polygon"]])
        upper_value = re.sub(r"\s+", "", upper.text)
        lower_value = re.sub(r"\s+", "", lower.text)
        replacements[ids[0]] = {
            "id": f"{ids[0]}-dim-1", "kind": "linear",
            "raw_text": " | ".join(part.text for part in parts),
            "value": f"{base.text}{upper_value}/{lower_value}", "unit": None,
            "confidence": min(part.block["confidence"] for part in parts),
            "polygon": [[x1, y1], [x2, y1], [x2, y2], [x1, y2]],
            "component_ocr_ids": ids,
        }
        absorbed.update(ids[1:])
    if replacements:
        candidates = [
            replacements.get(candidate["id"].removesuffix("-dim-1"), candidate)
            for candidate in candidates
            if candidate["id"].removesuffix("-dim-1") not in absorbed
        ]
    return candidates


def _geometry_primitives(image: np.ndarray) -> list[dict[str, Any]]:
    height, width = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    edges = cv2.Canny(gray, 50, 150, apertureSize=3)
    min_length = max(32, int(min(width, height) * 0.025))
    found = cv2.HoughLinesP(
        edges, 1, np.pi / 180, threshold=max(35, min_length),
        minLineLength=min_length, maxLineGap=max(8, min_length // 3)
    )
    lines: list[tuple[float, tuple[int, int, int, int]]] = []
    if found is not None:
        for line in found[:, 0, :]:
            x1, y1, x2, y2 = (int(value) for value in line)
            lines.append((float(np.hypot(x2 - x1, y2 - y1)), (x1, y1, x2, y2)))
    lines.sort(key=lambda item: item[0], reverse=True)
    unique_lines: list[tuple[float, tuple[int, int, int, int]]] = []
    for candidate in lines:
        length, (x1, y1, x2, y2) = candidate
        ux, uy = (x2 - x1) / length, (y2 - y1) / length
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        is_duplicate = False
        for previous_length, (px1, py1, px2, py2) in unique_lines:
            pvx, pvy = (px2 - px1) / previous_length, (py2 - py1) / previous_length
            angle_similarity = abs(ux * pvx + uy * pvy)
            if angle_similarity < 0.998:
                continue
            pcx, pcy = (px1 + px2) / 2, (py1 + py2) / 2
            perpendicular_distance = abs((cx - pcx) * pvy - (cy - pcy) * pvx)
            if perpendicular_distance > 4:
                continue
            first_projection = sorted((x1 * pvx + y1 * pvy, x2 * pvx + y2 * pvy))
            previous_projection = sorted((px1 * pvx + py1 * pvy, px2 * pvx + py2 * pvy))
            overlap = max(0.0, min(first_projection[1], previous_projection[1]) - max(first_projection[0], previous_projection[0]))
            if overlap / min(length, previous_length) >= 0.65:
                is_duplicate = True
                break
        if not is_duplicate:
            unique_lines.append(candidate)

    primitives: list[dict[str, Any]] = []
    for index, (length, (x1, y1, x2, y2)) in enumerate(unique_lines[:250]):
        confidence = min(0.98, 0.45 + length / max(width, height) * 0.5)
        primitives.append({
            "id": f"line-{index + 1}", "kind": "line", "points": [[x1, y1], [x2, y2]],
            "center": None, "radius": None, "confidence": round(confidence, 3),
        })

    blurred = cv2.medianBlur(gray, 5) if min(gray.shape[:2]) >= 5 else gray
    circles = cv2.HoughCircles(
        blurred, cv2.HOUGH_GRADIENT, dp=1.2, minDist=max(12, min(width, height) // 100),
        param1=100, param2=24, minRadius=max(4, min(width, height) // 700),
        maxRadius=max(8, min(width, height) // 12)
    )
    if circles is not None:
        for index, (x, y, radius) in enumerate(sorted(circles[0], key=lambda circle: circle[2], reverse=True)[:100]):
            primitives.append({
                "id": f"circle-{index + 1}", "kind": "circle", "points": [],
                "center": [round(float(x), 2), round(float(y), 2)],
                "radius": round(float(radius), 2), "confidence": 0.55,
            })
    return primitives


class DrawingAnalyzer:
    def analyze(self, image_path: Path, ocr_image_path: Path | None = None) -> dict[str, Any]:
        image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError("Processed drawing image could not be read.")
        ocr_image = cv2.imread(str(ocr_image_path), cv2.IMREAD_UNCHANGED) if ocr_image_path and ocr_image_path.exists() else None
        if ocr_image is None:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            scale = min(1.0, 3200 / max(gray.shape[:2]))
            if scale < 1.0:
                gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
            ocr_image = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8)).apply(gray)
        if ocr_image.ndim == 2:
            ocr_image = cv2.cvtColor(ocr_image, cv2.COLOR_GRAY2BGR)
        blocks = _ocr_regions(ocr_image, image)
        return {
            "image_width": int(image.shape[1]), "image_height": int(image.shape[0]),
            "pipeline_version": ANALYSIS_VERSION, "ocr_blocks": blocks,
            "dimension_candidates": _dimension_candidates(blocks),
            "geometry_primitives": _geometry_primitives(image),
        }
