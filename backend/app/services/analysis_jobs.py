from __future__ import annotations

import logging
import threading
import uuid
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from typing import Literal

from app.core.exceptions import DrawingNotFoundError, PreprocessingError, ReviewedAnalysisError
from app.schemas.analysis import AnalysisJobRead


Progress = Callable[[Literal["preparing", "analyzing", "saving"], int, int | None], None]
ACTIVE_PHASES = {"preparing", "analyzing", "saving"}
logger = logging.getLogger(__name__)


class DrawingWorkBusy(RuntimeError):
    pass


class AnalysisCancelled(Exception):
    pass


class AnalysisJobs:
    """Single-process job coordination for the local desktop service."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="drawing-analysis")
        self._current: AnalysisJobRead | None = None
        self._working_on: str | None = None
        self._editing: set[str] = set()

    def current(self) -> AnalysisJobRead | None:
        with self._lock:
            return self._current

    def _reserve_work(self, drawing_id: str) -> None:
        if self._working_on is not None:
            raise DrawingWorkBusy("Another drawing operation is running. Wait for it to finish or stop the analysis.")
        if drawing_id in self._editing:
            raise DrawingWorkBusy("A review is being saved. Try again in a moment.")
        self._working_on = drawing_id

    @contextmanager
    def heavy_operation(self, drawing_id: str) -> Iterator[None]:
        with self._lock:
            self._reserve_work(drawing_id)
        try:
            yield
        finally:
            with self._lock:
                self._working_on = None

    @contextmanager
    def edit(self, drawing_id: str) -> Iterator[None]:
        with self._lock:
            if self._working_on == drawing_id or drawing_id in self._editing:
                raise DrawingWorkBusy("This drawing is being updated. Wait for the update to finish.")
            self._editing.add(drawing_id)
        try:
            yield
        finally:
            with self._lock:
                self._editing.remove(drawing_id)

    def start(self, drawing_id: str, filename: str, run: Callable[[Progress], None]) -> AnalysisJobRead:
        with self._lock:
            current = self._current
            if current and current.drawing_id == drawing_id and current.phase in ACTIVE_PHASES:
                return current
            self._reserve_work(drawing_id)
            job = AnalysisJobRead(id=uuid.uuid4().hex, drawing_id=drawing_id, filename=filename, phase="preparing")
            self._current = job
            try:
                self._worker.submit(self._run, job, run)
            except Exception:
                self._current = current
                self._working_on = None
                raise
            return job

    def cancel(self, job_id: str) -> AnalysisJobRead | None:
        with self._lock:
            job = self._current
            if job is None or job.id != job_id:
                return None
            if job.phase in {"preparing", "analyzing"}:
                job = job.model_copy(update={"cancel_requested": True})
                self._current = job
            return job

    def _run(self, job: AnalysisJobRead, run: Callable[[Progress], None]) -> None:
        current = job

        def progress(phase: Literal["preparing", "analyzing", "saving"], done: int, total: int | None) -> None:
            nonlocal current
            with self._lock:
                assert self._current is not None
                current = self._current
                if current.cancel_requested:
                    raise AnalysisCancelled
                current = current.model_copy(update={
                    "phase": phase, "pages_completed": done, "pages_total": total,
                })
                self._current = current

        phase, error = "completed", None
        try:
            run(progress)
        except AnalysisCancelled:
            phase = "cancelled"
        except (DrawingNotFoundError, PreprocessingError, ReviewedAnalysisError) as exc:
            phase, error = "failed", str(exc)
        except Exception:
            logger.exception("Analysis job failed for drawing %s", job.drawing_id)
            phase, error = "failed", "Analysis failed. Try again or check the ForgeSight log."
        finally:
            with self._lock:
                assert self._current is not None
                current = self._current
                self._current = current.model_copy(update={
                    "phase": "cancelled" if current.cancel_requested else phase,
                    "error": None if current.cancel_requested else error,
                })
                self._working_on = None

    def close(self) -> None:
        job = self.current()
        if job is not None:
            self.cancel(job.id)
        self._worker.shutdown(wait=True)
