from collections.abc import Iterator

from fastapi import Depends, HTTPException, Request

from app.services.analysis_jobs import AnalysisJobs, DrawingWorkBusy


def get_analysis_jobs(request: Request) -> AnalysisJobs:
    return request.app.state.analysis_jobs


def reserve_drawing_work(
    drawing_id: str, jobs: AnalysisJobs = Depends(get_analysis_jobs)
) -> Iterator[None]:
    try:
        with jobs.heavy_operation(drawing_id):
            yield
    except DrawingWorkBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


def reserve_drawing_review(
    drawing_id: str, jobs: AnalysisJobs = Depends(get_analysis_jobs)
) -> Iterator[None]:
    try:
        with jobs.edit(drawing_id):
            yield
    except DrawingWorkBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
