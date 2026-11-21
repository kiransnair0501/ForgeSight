from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class PreprocessingArtifactRead(BaseModel):
    id: str
    drawing_id: str
    page_number: int = Field(ge=1)
    source_width: int = Field(gt=0)
    source_height: int = Field(gt=0)
    processed_width: int = Field(gt=0)
    processed_height: int = Field(gt=0)
    skew_angle_degrees: float
    perspective_corrected: bool
    contour_count: int = Field(ge=0)
    pipeline_version: str
    processing_steps: list[str]
    processed_image_url: str
    created_at: datetime


class PreprocessingRunResponse(BaseModel):
    drawing_id: str
    artifact_count: int = Field(ge=0)
    artifacts: list[PreprocessingArtifactRead]
