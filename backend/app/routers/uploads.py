from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import UploadValidationError
from app.database.session import get_db
from app.models.drawing import Drawing
from app.repositories.drawing_repository import DrawingRepository
from app.schemas.drawing import DrawingListResponse, DrawingRead
from app.services.file_validator import UploadFileValidator
from app.services.storage_service import FileStorageService
from app.services.thumbnail_service import ThumbnailService
from app.services.upload_service import DrawingUploadService


router = APIRouter(prefix="/uploads", tags=["uploads"])


def _service(settings: Settings, db: Session) -> DrawingUploadService:
    return DrawingUploadService(
        settings=settings,
        repository=DrawingRepository(db),
        storage=FileStorageService(settings),
        thumbnails=ThumbnailService(settings),
        validator=UploadFileValidator(settings),
    )


def _drawing_to_read(drawing: Drawing, api_prefix: str, has_analysis: bool = False) -> DrawingRead:
    return DrawingRead(
        id=drawing.id,
        original_filename=drawing.original_filename,
        content_type=drawing.content_type,
        file_extension=drawing.file_extension,
        file_size_bytes=drawing.file_size_bytes,
        sha256=drawing.sha256,
        upload_status=drawing.upload_status,
        has_analysis=has_analysis,
        thumbnail_url=f"{api_prefix}/uploads/{drawing.id}/thumbnail" if drawing.thumbnail_path else None,
        download_url=f"{api_prefix}/uploads/{drawing.id}/file",
        created_at=drawing.created_at,
    )


@router.post("", response_model=DrawingRead, status_code=201)
async def upload_drawing(
    file: UploadFile = File(...),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> DrawingRead:
    try:
        drawing = await _service(settings, db).ingest(file)
    except UploadValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return _drawing_to_read(drawing, settings.api_prefix)


@router.get("", response_model=DrawingListResponse)
def list_drawings(
    limit: int = Query(default=20, ge=1, le=100),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> DrawingListResponse:
    repository = DrawingRepository(db)
    items = [
        _drawing_to_read(drawing, settings.api_prefix, has_analysis)
        for drawing, has_analysis in repository.list_recent_with_analysis(limit)
    ]
    return DrawingListResponse(items=items)


@router.get("/{drawing_id}", response_model=DrawingRead)
def get_drawing(
    drawing_id: str,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> DrawingRead:
    drawing = DrawingRepository(db).get(drawing_id)
    if drawing is None:
        raise HTTPException(status_code=404, detail="Drawing not found.")
    repository = DrawingRepository(db)
    return _drawing_to_read(drawing, settings.api_prefix, repository.has_analysis(drawing_id))


@router.get("/{drawing_id}/thumbnail")
def get_thumbnail(drawing_id: str, db: Session = Depends(get_db)) -> FileResponse:
    drawing = DrawingRepository(db).get(drawing_id)
    if drawing is None or drawing.thumbnail_path is None:
        raise HTTPException(status_code=404, detail="Thumbnail not found.")
    thumbnail_path = Path(drawing.thumbnail_path)
    if not thumbnail_path.exists():
        raise HTTPException(status_code=404, detail="Thumbnail file is missing.")
    return FileResponse(thumbnail_path, media_type="image/png", filename=f"{drawing_id}.png")


@router.get("/{drawing_id}/file")
def get_file(drawing_id: str, db: Session = Depends(get_db)) -> FileResponse:
    drawing = DrawingRepository(db).get(drawing_id)
    if drawing is None:
        raise HTTPException(status_code=404, detail="Drawing not found.")
    storage_path = Path(drawing.storage_path)
    if not storage_path.exists():
        raise HTTPException(status_code=404, detail="Drawing file is missing.")
    return FileResponse(
        storage_path,
        media_type=drawing.content_type,
        filename=drawing.original_filename,
    )
