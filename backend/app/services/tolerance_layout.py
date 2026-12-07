from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


_NOMINAL = re.compile(r"\d+(?:[.,]\d+)?")
_UPPER = re.compile(r"\+\s*(?:\d*[.,]\d+)")
_LOWER = re.compile(r"(?:0(?:[.,]0+)?|-\s*\d*[.,]\d+)")
_MIN_CONFIDENCE = 0.90


@dataclass(frozen=True)
class _Region:
    block: dict[str, Any]
    text: str
    bounds: tuple[float, float, float, float]

    def project(self, vertical: bool, direction: int) -> tuple[float, float, float, float]:
        left, top, right, bottom = self.bounds
        # Local axes follow reading direction and the direction down the text line.
        if vertical:
            return (top, bottom, -right, -left) if direction == 1 else (-bottom, -top, left, right)
        return (left, right, top, bottom) if direction == 1 else (-right, -left, -bottom, -top)


def stacked_tolerances(
    readings: list[tuple[dict[str, Any], str]],
) -> list[tuple[_Region, _Region, _Region]]:
    upper, lower, nominal = [], [], []
    for block, text in readings:
        if block["confidence"] < _MIN_CONFIDENCE or not block["polygon"]:
            continue
        if _UPPER.fullmatch(text):
            bucket = upper
        elif _LOWER.fullmatch(text):
            bucket = lower
        elif _NOMINAL.fullmatch(text):
            bucket = nominal
        else:
            continue
        xs, ys = zip(*block["polygon"])
        bucket.append(_Region(block, text, (min(xs), min(ys), max(xs), max(ys))))

    proposals: list[tuple[float, _Region, _Region, _Region]] = []
    for high in upper:
        x1, y1, x2, y2 = high.bounds
        width, height = x2 - x1, y2 - y1
        char_height = min(width, height)
        if char_height <= 0 or max(width, height) < 1.6 * char_height:
            continue
        vertical = height > width
        for direction in (1, -1):
            start, end, top, bottom = high.project(vertical, direction)
            high_center = (top + bottom) / 2
            nearby_lower = []
            for low in lower:
                low_start, low_end, low_top, low_bottom = low.project(vertical, direction)
                low_center = (low_top + low_bottom) / 2
                # The two deviations share an anchor and lie on separate, nearby lines.
                if (
                    abs(low_start - start) <= 0.65 * char_height
                    and 0.28 * char_height <= low_center - high_center <= 1.35 * char_height
                    and 0.45 * char_height <= low_bottom - low_top <= 1.6 * char_height
                    and low_end <= end + 0.65 * char_height
                ):
                    nearby_lower.append((low, low_center, low_start))
            if not nearby_lower:
                continue
            for base in nominal:
                base_start, base_end, base_top, base_bottom = base.project(vertical, direction)
                base_center = (base_top + base_bottom) / 2
                if (
                    base_start >= start
                    or not -0.55 * char_height <= start - base_end <= char_height
                    or not 0.2 * char_height <= base_center - high_center <= 1.35 * char_height
                    or not 0.7 * char_height <= base_bottom - base_top <= 2.2 * char_height
                ):
                    continue
                for low, low_center, low_start in nearby_lower:
                    if abs(base_center - (high_center + low_center) / 2) > 0.52 * char_height:
                        continue
                    cost = (abs(start - base_end) + abs(low_start - start)) / char_height
                    proposals.append((cost, base, high, low))

    chosen = []
    used: set[str] = set()
    for cost, base, high, low in sorted(proposals, key=lambda item: item[0]):
        ids = {part.block["id"] for part in (base, high, low)}
        if ids & used:
            continue
        # Do not assemble ambiguous values competing for the same source boxes.
        if any(
            abs(other_cost - cost) < 0.25
            and (other_base.text, other_high.text, other_low.text) != (base.text, high.text, low.text)
            and ids.intersection(part.block["id"] for part in (other_base, other_high, other_low))
            for other_cost, other_base, other_high, other_low in proposals
        ):
            continue
        chosen.append((base, high, low))
        used.update(ids)
    return chosen
