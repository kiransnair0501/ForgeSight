from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from app.core.config import Settings
from app.core.exceptions import PreprocessingError


PIPELINE_VERSION = "opencv-v2"


@dataclass(frozen=True)
class ImageProcessingResult:
    image: np.ndarray
    ocr_image: np.ndarray
    source_width: int
    source_height: int
    processed_width: int
    processed_height: int
    skew_angle_degrees: float
    perspective_corrected: bool
    contour_count: int
    processing_steps: list[str]


class EngineeringDrawingPreprocessor:
    def __init__(self, settings: Settings) -> None:
        self._target_long_edge = settings.preprocessing_target_long_edge

    def process(self, image: np.ndarray) -> ImageProcessingResult:
        if image is None or image.size == 0:
            raise PreprocessingError("Cannot preprocess an empty image.")

        source_height, source_width = image.shape[:2]
        steps = [
            "resolution_normalization",
            "perspective_correction",
            "grayscale_conversion",
            "denoising",
            "skew_correction",
            "adaptive_thresholding",
            "contour_enhancement",
        ]

        normalized = self._normalize_resolution(image)
        perspective_image, perspective_corrected = self._correct_perspective(normalized)
        perspective_image = self._normalize_resolution(perspective_image)
        grayscale = cv2.cvtColor(perspective_image, cv2.COLOR_BGR2GRAY)
        denoised = cv2.fastNlMeansDenoising(grayscale, None, h=3, templateWindowSize=7, searchWindowSize=21)
        skew_angle = self._estimate_skew_angle(denoised)
        deskewed = self._rotate_grayscale(denoised, skew_angle) if abs(skew_angle) >= 0.25 else denoised
        thresholded = cv2.adaptiveThreshold(
            deskewed,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            35,
            5,
        )
        enhanced = self._enhance_contours(thresholded)
        ocr_image = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8)).apply(deskewed)
        contour_count = self._count_foreground_contours(enhanced)
        processed_height, processed_width = enhanced.shape[:2]

        return ImageProcessingResult(
            image=enhanced,
            ocr_image=ocr_image,
            source_width=source_width,
            source_height=source_height,
            processed_width=processed_width,
            processed_height=processed_height,
            skew_angle_degrees=round(float(skew_angle), 3),
            perspective_corrected=perspective_corrected,
            contour_count=contour_count,
            processing_steps=steps,
        )

    def write_png(self, image: np.ndarray, output_path: Path) -> None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        success, encoded = cv2.imencode(".png", image)
        if not success:
            raise PreprocessingError("Could not encode processed drawing image.")
        encoded.tofile(str(output_path))

    def _normalize_resolution(self, image: np.ndarray) -> np.ndarray:
        height, width = image.shape[:2]
        longest_edge = max(height, width)
        if longest_edge <= 0:
            raise PreprocessingError("Cannot normalize an image with invalid dimensions.")

        scale = self._target_long_edge / longest_edge
        scale = min(max(scale, 0.25), 3.0)
        if abs(scale - 1.0) < 0.05:
            return image.copy()

        interpolation = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_CUBIC
        return cv2.resize(image, None, fx=scale, fy=scale, interpolation=interpolation)

    def _correct_perspective(self, image: np.ndarray) -> tuple[np.ndarray, bool]:
        height, width = image.shape[:2]
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)
        edges = cv2.Canny(blurred, 50, 150)
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
        closed = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel)
        contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        page_area = float(height * width)
        for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:8]:
            area = cv2.contourArea(contour)
            if area < page_area * 0.25:
                continue
            perimeter = cv2.arcLength(contour, True)
            approx = cv2.approxPolyDP(contour, 0.02 * perimeter, True)
            if len(approx) != 4:
                continue

            points = approx.reshape(4, 2).astype("float32")
            if self._looks_like_full_frame(points, width, height):
                return image, False
            if not self._contains_other_drawing_content(points, contour, contours, page_area):
                continue
            warped = self._four_point_warp(image, points)
            return warped, True

        return image, False

    def _contains_other_drawing_content(
        self,
        points: np.ndarray,
        page_contour: np.ndarray,
        contours: list[np.ndarray],
        page_area: float,
    ) -> bool:
        min_content_area = page_area * 0.005
        for contour in contours:
            if contour is page_contour or cv2.contourArea(contour) < min_content_area:
                continue
            moments = cv2.moments(contour)
            if moments["m00"] == 0:
                continue
            center = (moments["m10"] / moments["m00"], moments["m01"] / moments["m00"])
            if cv2.pointPolygonTest(points, center, False) < 0:
                return False
        return True

    def _looks_like_full_frame(self, points: np.ndarray, width: int, height: int) -> bool:
        ordered = self._order_points(points)
        expected = np.array(
            [[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]],
            dtype="float32",
        )
        distances = np.linalg.norm(ordered - expected, axis=1)
        tolerance = max(width, height) * 0.03
        return bool(np.all(distances < tolerance))

    def _four_point_warp(self, image: np.ndarray, points: np.ndarray) -> np.ndarray:
        rect = self._order_points(points)
        top_left, top_right, bottom_right, bottom_left = rect

        width_a = np.linalg.norm(bottom_right - bottom_left)
        width_b = np.linalg.norm(top_right - top_left)
        max_width = max(int(width_a), int(width_b), 1)

        height_a = np.linalg.norm(top_right - bottom_right)
        height_b = np.linalg.norm(top_left - bottom_left)
        max_height = max(int(height_a), int(height_b), 1)

        destination = np.array(
            [[0, 0], [max_width - 1, 0], [max_width - 1, max_height - 1], [0, max_height - 1]],
            dtype="float32",
        )
        matrix = cv2.getPerspectiveTransform(rect, destination)
        return cv2.warpPerspective(image, matrix, (max_width, max_height), borderValue=(255, 255, 255))

    def _order_points(self, points: np.ndarray) -> np.ndarray:
        rect = np.zeros((4, 2), dtype="float32")
        point_sum = points.sum(axis=1)
        rect[0] = points[np.argmin(point_sum)]
        rect[2] = points[np.argmax(point_sum)]

        point_diff = np.diff(points, axis=1)
        rect[1] = points[np.argmin(point_diff)]
        rect[3] = points[np.argmax(point_diff)]
        return rect

    def _estimate_skew_angle(self, grayscale: np.ndarray) -> float:
        edges = cv2.Canny(grayscale, 50, 150, apertureSize=3)
        min_line_length = max(40, int(min(grayscale.shape[:2]) * 0.08))
        lines = cv2.HoughLinesP(
            edges,
            rho=1,
            theta=np.pi / 180,
            threshold=80,
            minLineLength=min_line_length,
            maxLineGap=12,
        )
        if lines is None:
            return self._estimate_skew_from_foreground(grayscale)

        angles: list[float] = []
        for line in lines.reshape(-1, 4):
            x1, y1, x2, y2 = line
            angle = np.degrees(np.arctan2(y2 - y1, x2 - x1))
            while angle <= -45:
                angle += 90
            while angle > 45:
                angle -= 90
            if abs(angle) <= 20:
                angles.append(float(angle))

        if len(angles) < 3:
            return self._estimate_skew_from_foreground(grayscale)
        return float(np.median(angles))

    def _estimate_skew_from_foreground(self, grayscale: np.ndarray) -> float:
        _, binary = cv2.threshold(grayscale, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        points = cv2.findNonZero(binary)
        if points is None or len(points) < 50:
            return 0.0
        angle = cv2.minAreaRect(points)[-1]
        if angle < -45:
            angle = 90 + angle
        if angle > 45:
            angle -= 90
        return float(angle)

    def _rotate_grayscale(self, image: np.ndarray, angle: float) -> np.ndarray:
        height, width = image.shape[:2]
        center = (width / 2, height / 2)
        matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
        cos = abs(matrix[0, 0])
        sin = abs(matrix[0, 1])
        new_width = int((height * sin) + (width * cos))
        new_height = int((height * cos) + (width * sin))
        matrix[0, 2] += (new_width / 2) - center[0]
        matrix[1, 2] += (new_height / 2) - center[1]
        return cv2.warpAffine(image, matrix, (new_width, new_height), borderValue=255)

    def _enhance_contours(self, binary: np.ndarray) -> np.ndarray:
        close_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2))
        enhanced = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, close_kernel)
        return cv2.medianBlur(enhanced, 3)

    def _count_foreground_contours(self, binary: np.ndarray) -> int:
        inverted = cv2.bitwise_not(binary)
        contours, _ = cv2.findContours(inverted, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        return sum(1 for contour in contours if cv2.contourArea(contour) >= 8)
