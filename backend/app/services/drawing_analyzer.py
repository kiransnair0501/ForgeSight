from __future__ import annotations

import re
import threading
import unicodedata
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from rapidocr import RapidOCR


ANALYSIS_VERSION = "rapidocr-3.10-clahe-binary-opencv-primitives-v4"
_engine: RapidOCR | None = None
_engine_lock = threading.Lock()

_DIAMETER = re.compile(r"(?P<prefix>\d+\s*[-x×]\s*)?(?:Ø|⌀|ø|φ|Φ)\s*(?P<value>\d+(?:[.,]\d+)?)", re.I)
_RADIUS = re.compile(r"(?<![A-Za-z0-9])R\s*(?P<value>\d+(?:[.,]\d+)?)", re.I)
_ANGLE = re.compile(r"(?P<value>\d+(?:[.,]\d+)?)\s*(?:°|º|deg)", re.I)
_THREAD = re.compile(r"\bM\s*\d+(?:[.,]\d+)?(?:\s*[x×]\s*\d+(?:[.,]\d+)?)?\b", re.I)
_SQUARE = re.compile(r"□\s*\d+(?:[.,]\d+)?(?:\s*[A-Za-z]+\s*\d+)?", re.I)
_HOLES = re.compile(r"(?P<count>\d+)\s*[-x×]\s*(?:HOLES?\s*)?(?P<rest>(?:Ø|⌀|ø|φ|Φ)\s*\d+(?:[.,]\d+)?)", re.I)
_LINEAR = re.compile(r"(?<![A-Za-z])(?P<value>\d+(?:[.,]\d+)?)(?:\s*(?:±|\+/-)\s*\d+(?:[.,]\d+)?)?(?:\s*(?:mm|cm|in|inch))?\b", re.I)


def _get_engine() -> RapidOCR:
    global _engine
    if _engine is None:
        with _engine_lock:
            if _engine is None:
                _engine = RapidOCR()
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
    value = unicodedata.normalize("NFKC", text).lower()
    value = value.translate(str.maketrans({"φ": "ø", "Φ": "ø", "⌀": "ø", "Ø": "ø", "×": "x", "−": "-"}))
    value = re.sub(r"(?<=\d),(?=\d)", ".", value)
    return re.sub(r"\s+", "", value)


def _deduplicate_ocr_observations(observations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    observations.sort(key=lambda item: item["confidence"], reverse=True)
    unique: list[dict[str, Any]] = []
    for item in observations:
        if not item["text"] or not item["polygon"]:
            continue
        if any(
            _ocr_text_key(item["text"]) == _ocr_text_key(previous["text"])
            and _overlap_ratio(item["polygon"], previous["polygon"]) >= 0.42
            for previous in unique
        ):
            continue
        unique.append(item)
    return unique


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
            if scale > 1.0:
                binary_gray = cv2.resize(binary_gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
            result = engine(binary_gray)
            texts = result.txts if result.txts is not None else ()
            boxes = result.boxes if result.boxes is not None else ()
            scores = result.scores if result.scores is not None else ()
            for text, box, score in zip(texts, boxes, scores):
                polygon = [[round(float(px) / scale, 2), round(float(py) / scale, 2)] for px, py in box]
                observations.append({"text": str(text).strip(), "confidence": float(score), "polygon": polygon})

    unique = _deduplicate_ocr_observations(observations)
    unique.sort(key=lambda item: (_bounds(item["polygon"])[1], _bounds(item["polygon"])[0]))
    return [dict(id=f"ocr-{index + 1}", **item) for index, item in enumerate(unique[:600])]


def _dimension_candidates(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    for block in blocks:
        if block.get("review_status") == "rejected":
            continue
        raw = (
            block.get("reviewed_text")
            if block.get("review_status") == "corrected"
            else block["text"]
        ).strip()
        compact = raw.replace("⌀", "Ø").replace("ø", "Ø").replace("φ", "Ø").replace("Φ", "Ø")
        matches: list[tuple[str, str]] = []
        if match := _SQUARE.search(compact):
            matches.append(("square", match.group(0)))
        elif match := _HOLES.search(compact):
            matches.append(("hole_callout", match.group(0)))
        elif match := _DIAMETER.search(compact):
            matches.append(("diameter", match.group(0)))
        elif match := _RADIUS.search(compact):
            matches.append(("radius", match.group(0)))
        elif match := _ANGLE.search(compact):
            matches.append(("angle", match.group(0)))
        elif match := _THREAD.search(compact):
            matches.append(("thread", match.group(0)))
        else:
            for match in _LINEAR.finditer(compact):
                kind = "linear" if re.search(r"±|\+/-|mm|cm|inch", compact, re.I) else "numeric_callout"
                matches.append((kind, match.group(0)))
        for index, (kind, value) in enumerate(matches):
            candidates.append({
                "id": f"{block['id']}-dim-{index + 1}", "raw_text": raw, "kind": kind,
                "value": value.strip(), "unit": None, "confidence": block["confidence"],
                "polygon": block["polygon"],
            })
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
