from __future__ import annotations

import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from app.core.exceptions import DrawingNotFoundError, PreprocessingError, ReviewedAnalysisError
from app.models.analysis import DrawingAnalysisResult
from app.repositories.analysis_repository import AnalysisRepository
from app.repositories.drawing_repository import DrawingRepository
from app.repositories.preprocessing_repository import PreprocessingRepository
from app.services.drawing_analyzer import DrawingAnalyzer
from app.services.analysis_jobs import Progress


class PreprocessingRunner(Protocol):
    def preprocess(self, drawing_id: str, *, checkpoint: Callable[[], None] | None = None): ...
    def list_artifacts(self, drawing_id: str): ...


class DrawingAnalysisService:
    def __init__(
        self,
        drawing_repository: DrawingRepository,
        preprocessing_repository: PreprocessingRepository,
        analysis_repository: AnalysisRepository,
        preprocessing_service: PreprocessingRunner,
        analyzer: DrawingAnalyzer,
    ) -> None:
        self._drawings = drawing_repository
        self._preprocessing = preprocessing_repository
        self._analyses = analysis_repository
        self._preprocessing_service = preprocessing_service
        self._analyzer = analyzer

    def analyze(
        self, drawing_id: str, *, progress: Progress | None = None, replace_reviewed: bool = False,
    ) -> list[DrawingAnalysisResult]:
        def preparing() -> None:
            if progress:
                progress("preparing", 0, None)

        preparing()
        if self._drawings.get(drawing_id) is None:
            raise DrawingNotFoundError("Drawing not found.")
        if not replace_reviewed and self._analyses.has_review(drawing_id):
            raise ReviewedAnalysisError()
        artifacts = self._preprocessing.list_by_drawing(drawing_id)
        if not artifacts:
            artifacts = self._preprocessing_service.preprocess(drawing_id, checkpoint=preparing)
        results: list[DrawingAnalysisResult] = []
        for artifact in artifacts:
            if progress:
                progress("analyzing", len(results), len(artifacts))
            image_path = Path(artifact.processed_image_path)
            ocr_image_path = image_path.with_name(f"{image_path.stem}-ocr.png")
            extracted = self._analyzer.analyze(image_path, ocr_image_path)
            results.append(DrawingAnalysisResult(
                id=str(uuid.uuid4()), drawing_id=drawing_id, page_number=artifact.page_number,
                preprocessing_artifact_id=artifact.id,
                image_width=extracted["image_width"], image_height=extracted["image_height"],
                pipeline_version=extracted["pipeline_version"],
                ocr_blocks=extracted["ocr_blocks"],
                dimension_candidates=extracted["dimension_candidates"],
                geometry_primitives=extracted["geometry_primitives"],
            ))
        if not results:
            raise PreprocessingError("Drawing contains no pages to analyze.")
        if progress:
            progress("saving", len(results), len(artifacts))
        return self._analyses.replace_for_drawing(drawing_id, results)

    def list_results(self, drawing_id: str) -> list[DrawingAnalysisResult]:
        if self._drawings.get(drawing_id) is None:
            raise DrawingNotFoundError("Drawing not found.")
        return self._analyses.list_by_drawing(drawing_id)
