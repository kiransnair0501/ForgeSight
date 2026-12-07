from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class OCRBlockRead(BaseModel):
    id: str
    text: str
    confidence: float = Field(ge=0, le=1)
    polygon: list[list[float]]
    review_status: Literal["pending", "accepted", "corrected", "rejected"] = "pending"
    reviewed_text: str | None = None
    source: Literal["model", "manual"] = "model"


class ManualOCRBlockCreate(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    polygon: list[list[float]] = Field(min_length=4, max_length=4)

    @model_validator(mode="after")
    def validate_rectangle(self) -> "ManualOCRBlockCreate":
        if len({(point[0], point[1]) for point in self.polygon if len(point) == 2}) != 4:
            raise ValueError("A manual OCR region requires four distinct corners.")
        return self


class OCRReviewUpdate(BaseModel):
    review_status: Literal["accepted", "corrected", "rejected"]
    reviewed_text: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_reviewed_text(self) -> "OCRReviewUpdate":
        if self.review_status == "corrected" and not (self.reviewed_text or "").strip():
            raise ValueError("Corrected text cannot be empty.")
        if self.review_status != "corrected" and self.reviewed_text is not None:
            raise ValueError("Reviewed text is only accepted for corrected blocks.")
        return self


class DimensionCandidateRead(BaseModel):
    id: str
    raw_text: str
    kind: Literal[
        "diameter", "radius", "angle", "thread", "hole_callout", "square", "linear", "numeric_callout"
    ]
    value: str
    unit: str | None = None
    confidence: float = Field(ge=0, le=1)
    polygon: list[list[float]]
    component_ocr_ids: list[str] | None = None


class GeometryPrimitiveRead(BaseModel):
    id: str
    kind: Literal["line", "circle"]
    points: list[list[float]] = Field(default_factory=list)
    center: list[float] | None = None
    radius: float | None = None
    confidence: float = Field(ge=0, le=1)


class AnalysisPageRead(BaseModel):
    id: str
    page_number: int = Field(ge=1)
    image_width: int = Field(gt=0)
    image_height: int = Field(gt=0)
    processed_image_url: str
    pipeline_version: str
    ocr_blocks: list[OCRBlockRead]
    dimension_candidates: list[DimensionCandidateRead]
    geometry_primitives: list[GeometryPrimitiveRead]
    created_at: datetime


class DrawingAnalysisRead(BaseModel):
    drawing_id: str
    page_count: int = Field(ge=0)
    pages: list[AnalysisPageRead]


AnalysisJobPhase = Literal["preparing", "analyzing", "saving", "completed", "cancelled", "failed"]


class AnalysisJobRead(BaseModel):
    id: str
    drawing_id: str
    filename: str
    phase: AnalysisJobPhase
    pages_completed: int = 0
    pages_total: int | None = None
    cancel_requested: bool = False
    error: str | None = None
