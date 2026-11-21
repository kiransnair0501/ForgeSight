from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class DrawingRead(BaseModel):
    id: str
    original_filename: str
    content_type: str
    file_extension: str
    file_size_bytes: int = Field(ge=0)
    sha256: str
    upload_status: str
    has_analysis: bool = False
    thumbnail_url: str | None
    download_url: str
    created_at: datetime


class DrawingListResponse(BaseModel):
    items: list[DrawingRead]
