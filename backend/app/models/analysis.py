from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


class DrawingAnalysisResult(Base):
    __tablename__ = "drawing_analysis_results"
    __table_args__ = (
        UniqueConstraint("drawing_id", "page_number", name="uq_drawing_analysis_page"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    drawing_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("drawings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    preprocessing_artifact_id: Mapped[str] = mapped_column(String(36), nullable=False)
    image_width: Mapped[int] = mapped_column(Integer, nullable=False)
    image_height: Mapped[int] = mapped_column(Integer, nullable=False)
    pipeline_version: Mapped[str] = mapped_column(String(64), nullable=False)
    ocr_blocks: Mapped[list[dict]] = mapped_column(JSON, nullable=False)
    dimension_candidates: Mapped[list[dict]] = mapped_column(JSON, nullable=False)
    geometry_primitives: Mapped[list[dict]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
