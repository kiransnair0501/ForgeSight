from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.analysis import DrawingAnalysisResult


class AnalysisRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def replace_for_drawing(
        self, drawing_id: str, results: list[DrawingAnalysisResult]
    ) -> list[DrawingAnalysisResult]:
        self._db.execute(
            delete(DrawingAnalysisResult).where(DrawingAnalysisResult.drawing_id == drawing_id)
        )
        self._db.add_all(results)
        self._db.commit()
        for result in results:
            self._db.refresh(result)
        return results

    def list_by_drawing(self, drawing_id: str) -> list[DrawingAnalysisResult]:
        statement = (
            select(DrawingAnalysisResult)
            .where(DrawingAnalysisResult.drawing_id == drawing_id)
            .order_by(DrawingAnalysisResult.page_number.asc())
        )
        return list(self._db.scalars(statement).all())

    def has_review(self, drawing_id: str) -> bool:
        blocks_by_page = self._db.scalars(
            select(DrawingAnalysisResult.ocr_blocks).where(DrawingAnalysisResult.drawing_id == drawing_id)
        )
        return any(
            block.get("review_status", "pending") != "pending" or block.get("source") == "manual"
            for blocks in blocks_by_page
            for block in blocks
        )
