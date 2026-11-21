from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


class DrawingPreprocessingArtifact(Base):
    __tablename__ = "drawing_preprocessing_artifacts"
    __table_args__ = (
        UniqueConstraint("drawing_id", "page_number", "pipeline_version", name="uq_preprocessed_page"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    drawing_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("drawings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    source_width: Mapped[int] = mapped_column(Integer, nullable=False)
    source_height: Mapped[int] = mapped_column(Integer, nullable=False)
    processed_width: Mapped[int] = mapped_column(Integer, nullable=False)
    processed_height: Mapped[int] = mapped_column(Integer, nullable=False)
    skew_angle_degrees: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    perspective_corrected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    contour_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    pipeline_version: Mapped[str] = mapped_column(String(32), nullable=False)
    processing_steps: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    processed_image_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )
