from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.analysis import DrawingAnalysisResult
from app.models.preprocessing import DrawingPreprocessingArtifact


class PreprocessingRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def replace_for_drawing(
        self,
        drawing_id: str,
        artifacts: list[DrawingPreprocessingArtifact],
    ) -> list[DrawingPreprocessingArtifact]:
        self._db.execute(
            delete(DrawingPreprocessingArtifact).where(
                DrawingPreprocessingArtifact.drawing_id == drawing_id
            )
        )
        self._db.execute(
            delete(DrawingAnalysisResult).where(DrawingAnalysisResult.drawing_id == drawing_id)
        )
        self._db.add_all(artifacts)
        self._db.commit()
        for artifact in artifacts:
            self._db.refresh(artifact)
        return artifacts

    def list_by_drawing(self, drawing_id: str) -> list[DrawingPreprocessingArtifact]:
        statement = (
            select(DrawingPreprocessingArtifact)
            .where(DrawingPreprocessingArtifact.drawing_id == drawing_id)
            .order_by(DrawingPreprocessingArtifact.page_number.asc())
        )
        return list(self._db.scalars(statement).all())

    def get(self, artifact_id: str) -> DrawingPreprocessingArtifact | None:
        return self._db.get(DrawingPreprocessingArtifact, artifact_id)
