from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image

from app.services.page_loader import DrawingPageLoader


class FakePdfPage:
    def __init__(self, width: float, height: float) -> None:
        self.width = width
        self.height = height
        self.scale = 0.0
        self.closed = False

    def get_size(self) -> tuple[float, float]:
        return self.width, self.height

    def render(self, scale: float):
        self.scale = scale
        size = (int(self.width * scale), int(self.height * scale))
        return SimpleNamespace(to_pil=lambda: Image.new("RGB", size, "white"))

    def close(self) -> None:
        self.closed = True


class FakePdf:
    def __init__(self, pages: list[FakePdfPage]) -> None:
        self.pages = pages
        self.closed = False

    def __len__(self) -> int:
        return len(self.pages)

    def __getitem__(self, index: int) -> FakePdfPage:
        return self.pages[index]

    def close(self) -> None:
        self.closed = True


def test_pdf_pages_render_to_target_resolution_and_stream(test_settings, monkeypatch, tmp_path: Path) -> None:
    pages = [FakePdfPage(595, 842), FakePdfPage(595, 842)]
    pdf = FakePdf(pages)
    monkeypatch.setitem(sys.modules, "pypdfium2", SimpleNamespace(PdfDocument=lambda _: pdf))
    loader = DrawingPageLoader(test_settings)

    loaded = loader._load_pdf_pages(tmp_path / "drawing.pdf")
    first_page = next(loaded)

    assert first_page.page_number == 1
    assert isinstance(first_page.image, np.ndarray)
    expected_size = (
        test_settings.preprocessing_target_long_edge,
        int(595 * test_settings.preprocessing_target_long_edge / 842),
    )
    assert first_page.image.shape[:2] == expected_size
    assert pages[0].closed is True
    assert pages[1].closed is False

    second_page = next(loaded)
    assert second_page.page_number == 2
    assert pages[1].closed is True
    try:
        next(loaded)
    except StopIteration:
        pass
    assert pdf.closed is True
