from __future__ import annotations

from pathlib import Path

from PIL import Image

from app.core.config import Settings
from app.core.exceptions import ThumbnailGenerationError


IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "tif", "tiff"}


class ThumbnailService:
    def __init__(self, settings: Settings) -> None:
        self._thumbnail_root = settings.thumbnail_storage_root
        self._size = (320, 240)

    def create_thumbnail(self, source_path: Path, drawing_id: str, extension: str) -> Path:
        self._thumbnail_root.mkdir(parents=True, exist_ok=True)
        target_path = self._thumbnail_root / f"{drawing_id}.png"

        try:
            image = self._load_source_image(source_path, extension)
            image = self._fit_to_canvas(image)
            image.save(target_path, format="PNG", optimize=True)
        except ThumbnailGenerationError:
            raise
        except Exception as exc:  # pragma: no cover - library-specific decoder details vary
            raise ThumbnailGenerationError("Could not generate a thumbnail for this drawing.") from exc

        return target_path

    def _load_source_image(self, source_path: Path, extension: str) -> Image.Image:
        if extension in IMAGE_EXTENSIONS:
            return Image.open(source_path)
        if extension == "pdf":
            return self._load_pdf_first_page(source_path)
        raise ThumbnailGenerationError("Unsupported drawing type for thumbnail generation.")

    def _load_pdf_first_page(self, source_path: Path) -> Image.Image:
        try:
            import pypdfium2 as pdfium
        except ImportError as exc:  # pragma: no cover - exercised when optional runtime is absent
            raise ThumbnailGenerationError("PDF thumbnail generation requires pypdfium2.") from exc

        pdf = pdfium.PdfDocument(str(source_path))
        try:
            if len(pdf) == 0:
                raise ThumbnailGenerationError("PDF does not contain any pages.")
            page = pdf[0]
            try:
                return page.render(scale=2).to_pil()
            finally:
                page.close()
        finally:
            pdf.close()

    def _fit_to_canvas(self, image: Image.Image) -> Image.Image:
        source = image.convert("RGB")
        source.thumbnail(self._size, Image.Resampling.LANCZOS)
        canvas = Image.new("RGB", self._size, "white")
        left = (self._size[0] - source.width) // 2
        top = (self._size[1] - source.height) // 2
        canvas.paste(source, (left, top))
        return canvas
