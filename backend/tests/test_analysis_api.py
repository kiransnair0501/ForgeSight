from __future__ import annotations

from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
from fastapi.testclient import TestClient

from app.routers.analysis import get_drawing_analyzer


class FakeAnalyzer:
    def analyze(self, image_path, ocr_image_path=None):
        assert image_path.exists()
        assert ocr_image_path is not None and ocr_image_path.exists()
        polygon = [[20.0, 30.0], [60.0, 30.0], [60.0, 50.0], [20.0, 50.0]]
        block = {"id": "ocr-1", "text": "Ø20", "confidence": 0.96, "polygon": polygon}
        return {
            "image_width": 600,
            "image_height": 400,
            "pipeline_version": "test-v1",
            "ocr_blocks": [block],
            "dimension_candidates": [{
                "id": "ocr-1-dim-1", "raw_text": "Ø20", "kind": "diameter",
                "value": "Ø20", "unit": None, "confidence": 0.96, "polygon": polygon,
            }],
            "geometry_primitives": [{
                "id": "line-1", "kind": "line", "points": [[10, 20], [90, 20]],
                "center": None, "radius": None, "confidence": 0.75,
            }],
        }


def _png_bytes() -> bytes:
    image = np.full((400, 600, 3), 255, dtype=np.uint8)
    cv2.rectangle(image, (30, 30), (570, 370), (0, 0, 0), 3)
    success, encoded = cv2.imencode(".png", image)
    assert success
    return encoded.tobytes()


def test_analysis_runs_persists_and_serves_page_results(client: TestClient) -> None:
    client.app.dependency_overrides[get_drawing_analyzer] = FakeAnalyzer
    upload = client.post(
        "/api/v1/uploads",
        files={"file": ("labeled-bracket.png", BytesIO(_png_bytes()), "image/png")},
    )
    assert upload.status_code == 201
    drawing_id = upload.json()["id"]

    run = client.post(f"/api/v1/drawings/{drawing_id}/analysis")

    assert run.status_code == 200
    page = run.json()["pages"][0]
    assert page["page_number"] == 1
    assert page["dimension_candidates"][0]["value"] == "Ø20"
    assert page["ocr_blocks"][0]["review_status"] == "pending"
    assert page["geometry_primitives"][0]["kind"] == "line"
    image_response = client.get(page["processed_image_url"])
    assert image_response.status_code == 200

    stored = client.get(f"/api/v1/drawings/{drawing_id}/analysis")
    assert stored.status_code == 200
    assert stored.json()["pages"][0]["id"] == page["id"]
    assert client.get("/api/v1/uploads").json()["items"][0]["has_analysis"] is True

    manual = client.post(
        f"/api/v1/drawings/{drawing_id}/analysis/pages/1/ocr",
        json={"text": "R6", "polygon": [[100, 100], [150, 100], [150, 125], [100, 125]]},
    )
    assert manual.status_code == 200
    manual_block = next(block for block in manual.json()["pages"][0]["ocr_blocks"] if block["source"] == "manual")
    assert manual_block["review_status"] == "accepted"
    assert any(candidate["value"] == "R6" for candidate in manual.json()["pages"][0]["dimension_candidates"])
    assert any(block["id"] == manual_block["id"] for block in client.get(
        f"/api/v1/drawings/{drawing_id}/analysis"
    ).json()["pages"][0]["ocr_blocks"])

    corrected = client.patch(
        f"/api/v1/drawings/{drawing_id}/analysis/pages/1/ocr/ocr-1",
        json={"review_status": "corrected", "reviewed_text": "R8"},
    )
    assert corrected.status_code == 200
    reviewed_page = corrected.json()["pages"][0]
    assert reviewed_page["ocr_blocks"][0]["review_status"] == "corrected"
    assert reviewed_page["dimension_candidates"][0]["kind"] == "radius"
    assert reviewed_page["dimension_candidates"][0]["value"] == "R8"

    rejected = client.patch(
        f"/api/v1/drawings/{drawing_id}/analysis/pages/1/ocr/ocr-1",
        json={"review_status": "rejected"},
    )
    assert rejected.status_code == 200
    remaining_candidates = rejected.json()["pages"][0]["dimension_candidates"]
    assert [candidate["value"] for candidate in remaining_candidates] == ["R6"]

    rerun = client.post(f"/api/v1/drawings/{drawing_id}/preprocessing")
    assert rerun.status_code == 200
    invalidated = client.get(f"/api/v1/drawings/{drawing_id}/analysis")
    assert invalidated.status_code == 200
    assert invalidated.json()["page_count"] == 0
    assert client.get("/api/v1/uploads").json()["items"][0]["has_analysis"] is False


def test_analysis_returns_not_found_for_unknown_drawing(client: TestClient) -> None:
    client.app.dependency_overrides[get_drawing_analyzer] = FakeAnalyzer

    response = client.post("/api/v1/drawings/missing/analysis")

    assert response.status_code == 404


def test_built_frontend_is_served_from_backend(client: TestClient) -> None:
    frontend_index = Path(__file__).parents[2] / "frontend" / "dist" / "index.html"
    if not frontend_index.is_file():
        return

    response = client.get("/")

    assert response.status_code == 200
    assert '<div id="root"></div>' in response.text
