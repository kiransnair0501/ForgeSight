from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import DrawingNotFoundError, PreprocessingError
from app.database.session import get_db
from app.models.analysis import DrawingAnalysisResult
from app.repositories.analysis_repository import AnalysisRepository
from app.repositories.drawing_repository import DrawingRepository
from app.repositories.preprocessing_repository import PreprocessingRepository
from app.schemas.analysis import AnalysisPageRead, DrawingAnalysisRead, ManualOCRBlockCreate, OCRReviewUpdate
from app.services.analysis_service import DrawingAnalysisService
from app.services.drawing_analyzer import DrawingAnalyzer
from app.services.image_preprocessor import EngineeringDrawingPreprocessor
from app.services.page_loader import DrawingPageLoader
from app.services.preprocessing_service import DrawingPreprocessingService
from app.services.drawing_analyzer import _dimension_candidates


router = APIRouter(prefix="/drawings", tags=["analysis"])


def get_drawing_analyzer() -> DrawingAnalyzer:
    return DrawingAnalyzer()


def _service(settings: Settings, db: Session, analyzer: DrawingAnalyzer) -> DrawingAnalysisService:
    return DrawingAnalysisService(
        drawing_repository=DrawingRepository(db),
        preprocessing_repository=PreprocessingRepository(db),
        analysis_repository=AnalysisRepository(db),
        preprocessing_service=DrawingPreprocessingService(
            settings, DrawingRepository(db), PreprocessingRepository(db),
            DrawingPageLoader(settings), EngineeringDrawingPreprocessor(settings)
        ),
        analyzer=analyzer,
    )


def _response(
    drawing_id: str, results: list[DrawingAnalysisResult], api_prefix: str
) -> DrawingAnalysisRead:
    return DrawingAnalysisRead(
        drawing_id=drawing_id,
        page_count=len(results),
        pages=[AnalysisPageRead(
            id=result.id, page_number=result.page_number,
            image_width=result.image_width, image_height=result.image_height,
            processed_image_url=f"{api_prefix}/drawings/preprocessing-artifacts/{result.preprocessing_artifact_id}/image",
            pipeline_version=result.pipeline_version, ocr_blocks=result.ocr_blocks,
            dimension_candidates=result.dimension_candidates,
            geometry_primitives=result.geometry_primitives, created_at=result.created_at,
        ) for result in results],
    )


@router.post("/{drawing_id}/analysis", response_model=DrawingAnalysisRead)
def analyze_drawing(
    drawing_id: str,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
    analyzer: DrawingAnalyzer = Depends(get_drawing_analyzer),
) -> DrawingAnalysisRead:
    try:
        results = _service(settings, db, analyzer).analyze(drawing_id)
    except DrawingNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (PreprocessingError, ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _response(drawing_id, results, settings.api_prefix)


@router.get("/{drawing_id}/analysis", response_model=DrawingAnalysisRead)
def get_analysis(
    drawing_id: str,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
    analyzer: DrawingAnalyzer = Depends(get_drawing_analyzer),
) -> DrawingAnalysisRead:
    try:
        results = _service(settings, db, analyzer).list_results(drawing_id)
    except DrawingNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _response(drawing_id, results, settings.api_prefix)


@router.patch(
    "/{drawing_id}/analysis/pages/{page_number}/ocr/{block_id}",
    response_model=DrawingAnalysisRead,
)
def review_ocr_block(
    drawing_id: str,
    page_number: int,
    block_id: str,
    update: OCRReviewUpdate,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> DrawingAnalysisRead:
    if DrawingRepository(db).get(drawing_id) is None:
        raise HTTPException(status_code=404, detail="Drawing not found.")
    result = db.scalar(
        select(DrawingAnalysisResult).where(
            DrawingAnalysisResult.drawing_id == drawing_id,
            DrawingAnalysisResult.page_number == page_number,
        )
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Analysis page not found.")
    blocks = [dict(block) for block in result.ocr_blocks]
    block = next((item for item in blocks if item["id"] == block_id), None)
    if block is None:
        raise HTTPException(status_code=404, detail="OCR block not found.")
    block["review_status"] = update.review_status
    block["reviewed_text"] = update.reviewed_text if update.review_status == "corrected" else None
    result.ocr_blocks = blocks
    result.dimension_candidates = _dimension_candidates(blocks)
    db.commit()
    db.refresh(result)
    results = AnalysisRepository(db).list_by_drawing(drawing_id)
    return _response(drawing_id, results, settings.api_prefix)


@router.post(
    "/{drawing_id}/analysis/pages/{page_number}/ocr",
    response_model=DrawingAnalysisRead,
)
def add_manual_ocr_block(
    drawing_id: str,
    page_number: int,
    block_input: ManualOCRBlockCreate,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> DrawingAnalysisRead:
    if DrawingRepository(db).get(drawing_id) is None:
        raise HTTPException(status_code=404, detail="Drawing not found.")
    result = db.scalar(
        select(DrawingAnalysisResult).where(
            DrawingAnalysisResult.drawing_id == drawing_id,
            DrawingAnalysisResult.page_number == page_number,
        )
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Analysis page not found.")
    for x, y in block_input.polygon:
        if not (0 <= x <= result.image_width and 0 <= y <= result.image_height):
            raise HTTPException(status_code=422, detail="Manual OCR region must stay within the drawing page.")
    xs = [point[0] for point in block_input.polygon]
    ys = [point[1] for point in block_input.polygon]
    if max(xs) - min(xs) < 4 or max(ys) - min(ys) < 4:
        raise HTTPException(status_code=422, detail="Manual OCR region is too small.")
    blocks = [dict(block) for block in result.ocr_blocks]
    blocks.append({
        "id": f"manual-{uuid.uuid4().hex[:12]}",
        "text": block_input.text.strip(),
        "confidence": 1.0,
        "polygon": block_input.polygon,
        "review_status": "accepted",
        "reviewed_text": None,
        "source": "manual",
    })
    result.ocr_blocks = blocks
    result.dimension_candidates = _dimension_candidates(blocks)
    db.commit()
    refreshed_results = AnalysisRepository(db).list_by_drawing(drawing_id)
    return _response(drawing_id, refreshed_results, settings.api_prefix)
