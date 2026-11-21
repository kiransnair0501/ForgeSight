from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageSequence

from app.core.config import Settings
from app.core.exceptions import PreprocessingError
from app.models.drawing import Drawing


@dataclass(frozen=True)
class ImagePage:
    page_number: int
    image: np.ndarray


class DrawingPageLoader:
    def __init__(self, settings: Settings) -> None:
        self._max_pages = settings.preprocessing_max_pages
        self._target_long_edge = settings.preprocessing_target_long_edge

    def load_pages(self, drawing: Drawing) -> Iterator[ImagePage]:
        source_path = Path(drawing.storage_path)
        if not source_path.exists():
            raise PreprocessingError("Drawing file is missing from storage.")

        if drawing.file_extension == "pdf":
            yield from self._load_pdf_pages(source_path)
            return
        if drawing.file_extension in {"png", "jpg", "jpeg", "tif", "tiff"}:
            yield from self._load_image_pages(source_path)
            return

        raise PreprocessingError("Unsupported drawing type for preprocessing.")

    def _load_pdf_pages(self, source_path: Path) -> Iterator[ImagePage]:
        try:
            import pypdfium2 as pdfium
        except ImportError as exc:  # pragma: no cover
            raise PreprocessingError("PDF preprocessing requires pypdfium2.") from exc

        pdf = pdfium.PdfDocument(str(source_path))
        try:
            for page_index in range(min(len(pdf), self._max_pages)):
                page = pdf[page_index]
                try:
                    width, height = page.get_size()
                    longest_edge = max(width, height)
                    if longest_edge <= 0:
                        raise PreprocessingError("PDF page has invalid dimensions.")
                    scale = min(max(self._target_long_edge / longest_edge, 0.25), 6.0)
                    pil_image = page.render(scale=scale).to_pil().convert("RGB")
                    page_image = self._pil_to_bgr(pil_image)
                    pil_image.close()
                finally:
                    page.close()
                yield ImagePage(page_index + 1, page_image)
        finally:
            pdf.close()

    def _load_image_pages(self, source_path: Path) -> Iterator[ImagePage]:
        page_count = 0
        with Image.open(source_path) as image:
            for index, frame in enumerate(ImageSequence.Iterator(image)):
                if index >= self._max_pages:
                    break
                yield ImagePage(index + 1, self._pil_to_bgr(frame.convert("RGB")))
                page_count += 1
        if page_count == 0:
            raise PreprocessingError("Could not decode drawing image.")

    def _pil_to_bgr(self, image: Image.Image) -> np.ndarray:
        return cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
