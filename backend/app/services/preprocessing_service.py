from __future__ import annotations

import uuid
from collections.abc import Callable
from pathlib import Path

from app.core.config import Settings
from app.core.exceptions import DrawingNotFoundError, PreprocessingError
from app.models.preprocessing import DrawingPreprocessingArtifact
from app.repositories.drawing_repository import DrawingRepository
from app.repositories.preprocessing_repository import PreprocessingRepository
from app.services.image_preprocessor import EngineeringDrawingPreprocessor, PIPELINE_VERSION
from app.services.page_loader import DrawingPageLoader


class DrawingPreprocessingService:
    def __init__(
        self,
        settings: Settings,
        drawing_repository: DrawingRepository,
        preprocessing_repository: PreprocessingRepository,
        page_loader: DrawingPageLoader,
        preprocessor: EngineeringDrawingPreprocessor,
    ) -> None:
        self._settings = settings
        self._drawing_repository = drawing_repository
        self._preprocessing_repository = preprocessing_repository
        self._page_loader = page_loader
        self._preprocessor = preprocessor

    def preprocess(
        self, drawing_id: str, *, checkpoint: Callable[[], None] | None = None
    ) -> list[DrawingPreprocessingArtifact]:
        drawing = self._drawing_repository.get(drawing_id)
        if drawing is None:
            raise DrawingNotFoundError("Drawing not found.")

        output_root = self._settings.processed_storage_root / drawing_id
        output_root.mkdir(parents=True, exist_ok=True)
        previous_artifacts = self._preprocessing_repository.list_by_drawing(drawing.id)
        output_dir = output_root / uuid.uuid4().hex
        output_dir.mkdir()
        artifacts: list[DrawingPreprocessingArtifact] = []
        try:
            for page in self._page_loader.load_pages(drawing):
                if checkpoint:
                    checkpoint()
                result = self._preprocessor.process(page.image)
                output_path = output_dir / f"page_{page.page_number:03d}.png"
                ocr_path = output_path.with_name(f"{output_path.stem}-ocr.png")
                self._preprocessor.write_png(result.image, output_path)
                self._preprocessor.write_png(result.ocr_image, ocr_path)
                artifacts.append(
                    DrawingPreprocessingArtifact(
                        id=str(uuid.uuid4()),
                        drawing_id=drawing.id,
                        page_number=page.page_number,
                        source_width=result.source_width,
                        source_height=result.source_height,
                        processed_width=result.processed_width,
                        processed_height=result.processed_height,
                        skew_angle_degrees=result.skew_angle_degrees,
                        perspective_corrected=result.perspective_corrected,
                        contour_count=result.contour_count,
                        pipeline_version=PIPELINE_VERSION,
                        processing_steps=result.processing_steps,
                        processed_image_path=str(output_path),
                    )
                )
                if checkpoint:
                    checkpoint()
            if not artifacts:
                raise PreprocessingError("Drawing contains no pages to preprocess.")
            committed_artifacts = self._preprocessing_repository.replace_for_drawing(
                drawing.id,
                artifacts,
            )
        except Exception:
            self._remove_run_directory(output_dir)
            raise

        self._remove_superseded_files(previous_artifacts, output_root)
        return committed_artifacts

    def _remove_run_directory(self, run_dir: Path) -> None:
        try:
            for path in run_dir.iterdir():
                if path.is_file():
                    path.unlink(missing_ok=True)
            run_dir.rmdir()
        except OSError:
            pass

    def _remove_superseded_files(
        self,
        artifacts: list[DrawingPreprocessingArtifact],
        output_root: Path,
    ) -> None:
        root = output_root.resolve()
        for artifact in artifacts:
            candidate = Path(artifact.processed_image_path).absolute()
            try:
                candidate.relative_to(output_root.absolute())
            except ValueError:
                continue
            resolved = candidate.resolve()
            try:
                resolved.relative_to(root)
            except ValueError:
                continue
            companion = resolved.with_name(f"{resolved.stem}-ocr.png")
            for target in (resolved, companion):
                try:
                    target.resolve().relative_to(root)
                    target.unlink(missing_ok=True)
                except (OSError, ValueError):
                    pass
            try:
                resolved.parent.rmdir()
            except OSError:
                pass

    def list_artifacts(self, drawing_id: str) -> list[DrawingPreprocessingArtifact]:
        drawing = self._drawing_repository.get(drawing_id)
        if drawing is None:
            raise DrawingNotFoundError("Drawing not found.")
        return self._preprocessing_repository.list_by_drawing(drawing_id)
