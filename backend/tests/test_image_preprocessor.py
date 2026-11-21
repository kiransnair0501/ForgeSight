from __future__ import annotations

import cv2
import numpy as np
import pytest

from app.services.image_preprocessor import EngineeringDrawingPreprocessor


def _drawing_with_title_block() -> np.ndarray:
    image = np.full((600, 900, 3), 255, dtype=np.uint8)
    cv2.rectangle(image, (80, 80), (650, 430), (0, 0, 0), 4)
    cv2.line(image, (140, 170), (590, 170), (0, 0, 0), 3)
    cv2.circle(image, (370, 300), 55, (0, 0, 0), 3)
    cv2.rectangle(image, (700, 450), (860, 560), (0, 0, 0), 3)
    cv2.line(image, (700, 480), (860, 480), (0, 0, 0), 2)
    cv2.putText(image, "DWG-2042", (710, 515), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 1)
    cv2.putText(image, "TOL 0.10", (710, 545), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 1)
    return image


def _faint_detailed_drawing() -> np.ndarray:
    image = np.full((900, 1200, 3), 255, dtype=np.uint8)
    for shade in (185, 205, 220):
        color = (shade, shade, shade)
        cv2.line(image, (90, 120 + shade % 5), (1100, 120 + shade % 5), color, 1, cv2.LINE_AA)
        cv2.circle(image, (300 + shade, 350), 90, color, 1, cv2.LINE_AA)
        cv2.rectangle(image, (500, 250), (1050, 650), color, 1, cv2.LINE_AA)
        cv2.putText(
            image,
            "R 12 +/-0.05",
            (110, 760 + shade % 4),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            color,
            1,
            cv2.LINE_AA,
        )
    return image


def test_preprocessor_normalizes_and_enhances_synthetic_drawing(test_settings) -> None:
    image = np.full((600, 900, 3), 255, dtype=np.uint8)
    cv2.rectangle(image, (80, 80), (820, 520), (0, 0, 0), 4)
    cv2.line(image, (160, 180), (700, 180), (0, 0, 0), 3)
    cv2.circle(image, (450, 350), 70, (0, 0, 0), 3)

    result = EngineeringDrawingPreprocessor(test_settings).process(image)

    assert result.image.dtype == np.uint8
    assert result.image.ndim == 2
    assert max(result.processed_width, result.processed_height) == test_settings.preprocessing_target_long_edge
    assert result.contour_count > 0
    assert "adaptive_thresholding" in result.processing_steps


def test_preprocessor_preserves_faint_thin_linework(test_settings) -> None:
    result = EngineeringDrawingPreprocessor(test_settings).process(_faint_detailed_drawing())

    assert result.image.dtype == np.uint8
    assert result.image.ndim == 2
    assert np.count_nonzero(result.image == 0) > 70_000


def test_preprocessor_preserves_title_block_outside_part_frame(test_settings) -> None:
    result = EngineeringDrawingPreprocessor(test_settings).process(_drawing_with_title_block())

    assert result.perspective_corrected is False
    title_block = result.image[1180:1530, 1820:2320]
    assert np.count_nonzero(title_block == 0) > 100


@pytest.mark.parametrize("rotation_degrees", [-7, -3, 3, 7])
def test_preprocessor_estimates_known_skew(test_settings, rotation_degrees: float) -> None:
    image = _drawing_with_title_block()
    height, width = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), rotation_degrees, 1.0)
    rotated = cv2.warpAffine(image, matrix, (width, height), borderValue=(255, 255, 255))

    result = EngineeringDrawingPreprocessor(test_settings).process(rotated)

    assert result.perspective_corrected is False
    assert abs(result.skew_angle_degrees + rotation_degrees) < 0.25
    residual_skew = EngineeringDrawingPreprocessor(test_settings)._estimate_skew_angle(result.image)
    assert abs(residual_skew) < 0.25


def test_preprocessor_handles_empty_image(test_settings) -> None:
    image = np.empty((0, 0, 3), dtype=np.uint8)

    result = None
    try:
        result = EngineeringDrawingPreprocessor(test_settings).process(image)
    except Exception as exc:
        assert "empty image" in str(exc)
    assert result is None
