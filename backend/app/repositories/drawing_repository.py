from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.drawing import Drawing
from app.models.analysis import DrawingAnalysisResult


class DrawingRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def add(self, drawing: Drawing) -> Drawing:
        self._db.add(drawing)
        self._db.commit()
        self._db.refresh(drawing)
        return drawing

    def get(self, drawing_id: str) -> Drawing | None:
        return self._db.get(Drawing, drawing_id)

    def has_analysis(self, drawing_id: str) -> bool:
        statement = select(DrawingAnalysisResult.id).where(
            DrawingAnalysisResult.drawing_id == drawing_id
        ).limit(1)
        return self._db.scalar(statement) is not None

    def list_recent(self, limit: int = 20) -> list[Drawing]:
        statement = (
            select(Drawing)
            .order_by(Drawing.created_at.desc())
            .limit(max(1, min(limit, 100)))
        )
        return list(self._db.scalars(statement).all())

    def list_recent_with_analysis(self, limit: int = 20) -> list[tuple[Drawing, bool]]:
        has_analysis = (
            select(DrawingAnalysisResult.id)
            .where(DrawingAnalysisResult.drawing_id == Drawing.id)
            .exists()
        )
        statement = (
            select(Drawing, has_analysis.label("has_analysis"))
            .order_by(Drawing.created_at.desc())
            .limit(max(1, min(limit, 100)))
        )
        return [(drawing, bool(analyzed)) for drawing, analyzed in self._db.execute(statement)]
