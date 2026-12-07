from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.drawing_work import reserve_drawing_work
from app.core.config import Settings, get_settings
from app.core.exceptions import DrawingNotFoundError, PreprocessingError, ReviewedAnalysisError
from app.database.session import get_db
from app.models.preprocessing import DrawingPreprocessingArtifact
from app.repositories.analysis_repository import AnalysisRepository
from app.repositories.drawing_repository import DrawingRepository
from app.repositories.preprocessing_repository import PreprocessingRepository
from app.schemas.preprocessing import PreprocessingArtifactRead, PreprocessingRunResponse
from app.services.image_preprocessor import EngineeringDrawingPreprocessor
from app.services.page_loader import DrawingPageLoader
from app.services.preprocessing_service import DrawingPreprocessingService


router = APIRouter(prefix="/drawings", tags=["preprocessing"])


def _service(settings: Settings, db: Session) -> DrawingPreprocessingService:
    return DrawingPreprocessingService(
        settings=settings,
        drawing_repository=DrawingRepository(db),
        preprocessing_repository=PreprocessingRepository(db),
        page_loader=DrawingPageLoader(settings),
        preprocessor=EngineeringDrawingPreprocessor(settings),
    )


def _artifact_to_read(
    artifact: DrawingPreprocessingArtifact,
    api_prefix: str,
) -> PreprocessingArtifactRead:
    return PreprocessingArtifactRead(
        id=artifact.id,
        drawing_id=artifact.drawing_id,
        page_number=artifact.page_number,
        source_width=artifact.source_width,
        source_height=artifact.source_height,
        processed_width=artifact.processed_width,
        processed_height=artifact.processed_height,
        skew_angle_degrees=artifact.skew_angle_degrees,
        perspective_corrected=artifact.perspective_corrected,
        contour_count=artifact.contour_count,
        pipeline_version=artifact.pipeline_version,
        processing_steps=artifact.processing_steps,
        processed_image_url=f"{api_prefix}/drawings/preprocessing-artifacts/{artifact.id}/image",
        created_at=artifact.created_at,
    )


def _response(
    drawing_id: str,
    artifacts: list[DrawingPreprocessingArtifact],
    api_prefix: str,
) -> PreprocessingRunResponse:
    return PreprocessingRunResponse(
        drawing_id=drawing_id,
        artifact_count=len(artifacts),
        artifacts=[_artifact_to_read(artifact, api_prefix) for artifact in artifacts],
    )


@router.post(
    "/{drawing_id}/preprocessing", response_model=PreprocessingRunResponse, dependencies=[Depends(reserve_drawing_work)]
)
def preprocess_drawing(
    drawing_id: str,
    replace_reviewed: bool = False,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> PreprocessingRunResponse:
    if not replace_reviewed and AnalysisRepository(db).has_review(drawing_id):
        raise HTTPException(status_code=409, detail=str(ReviewedAnalysisError()))
    try:
        artifacts = _service(settings, db).preprocess(drawing_id)
    except DrawingNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PreprocessingError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _response(drawing_id, artifacts, settings.api_prefix)


@router.get("/{drawing_id}/preprocessing", response_model=PreprocessingRunResponse)
def list_preprocessing_artifacts(
    drawing_id: str,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> PreprocessingRunResponse:
    try:
        artifacts = _service(settings, db).list_artifacts(drawing_id)
    except DrawingNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _response(drawing_id, artifacts, settings.api_prefix)


@router.get("/preprocessing-artifacts/{artifact_id}/image")
def get_preprocessed_image(artifact_id: str, db: Session = Depends(get_db)) -> FileResponse:
    artifact = PreprocessingRepository(db).get(artifact_id)
    if artifact is None:
        raise HTTPException(status_code=404, detail="Preprocessing artifact not found.")
    image_path = Path(artifact.processed_image_path)
    if not image_path.exists():
        raise HTTPException(status_code=404, detail="Processed image file is missing.")
    return FileResponse(image_path, media_type="image/png", filename=f"{artifact.id}.png")
