from __future__ import annotations

from io import BytesIO

import cv2
import numpy as np
from fastapi.testclient import TestClient

from app.core.exceptions import PreprocessingError
from app.services.image_preprocessor import EngineeringDrawingPreprocessor


def _drawing_png() -> bytes:
    image = np.full((400, 600, 3), 255, dtype=np.uint8)
    cv2.rectangle(image, (40, 40), (560, 360), (0, 0, 0), 4)
    cv2.line(image, (100, 120), (500, 120), (0, 0, 0), 3)
    success, encoded = cv2.imencode(".png", image)
    assert success
    return encoded.tobytes()


def test_preprocessing_creates_page_artifact(client: TestClient) -> None:
    upload_response = client.post(
        "/api/v1/uploads",
        files={"file": ("drawing.png", BytesIO(_drawing_png()), "image/png")},
    )
    assert upload_response.status_code == 201
    drawing_id = upload_response.json()["id"]

    response = client.post(f"/api/v1/drawings/{drawing_id}/preprocessing")

    assert response.status_code == 200
    payload = response.json()
    assert payload["drawing_id"] == drawing_id
    assert payload["artifact_count"] == 1
    artifact = payload["artifacts"][0]
    assert artifact["page_number"] == 1
    assert artifact["processed_width"] > 0
    assert artifact["processed_image_url"].endswith("/image")

    image_response = client.get(artifact["processed_image_url"])
    assert image_response.status_code == 200
    assert image_response.headers["content-type"].startswith("image/png")
    assert artifact["pipeline_version"] == "opencv-v2"

    rerun = client.post(f"/api/v1/drawings/{drawing_id}/preprocessing")
    assert rerun.status_code == 200
    replacement = rerun.json()["artifacts"][0]
    assert replacement["id"] != artifact["id"]
    assert client.get(artifact["processed_image_url"]).status_code == 404
    assert client.get(replacement["processed_image_url"]).status_code == 200


def test_preprocessing_returns_not_found_for_unknown_drawing(client: TestClient) -> None:
    response = client.post("/api/v1/drawings/missing/preprocessing")

    assert response.status_code == 404


def test_failed_rerun_keeps_last_successful_artifact(client: TestClient, monkeypatch) -> None:
    upload_response = client.post(
        "/api/v1/uploads",
        files={"file": ("drawing.png", BytesIO(_drawing_png()), "image/png")},
    )
    drawing_id = upload_response.json()["id"]
    first_run = client.post(f"/api/v1/drawings/{drawing_id}/preprocessing")
    previous_artifact = first_run.json()["artifacts"][0]

    def fail_processing(self, image):
        raise PreprocessingError("Synthetic processing failure.")

    monkeypatch.setattr(EngineeringDrawingPreprocessor, "process", fail_processing)
    failed_run = client.post(f"/api/v1/drawings/{drawing_id}/preprocessing")

    assert failed_run.status_code == 422
    image_response = client.get(previous_artifact["processed_image_url"])
    assert image_response.status_code == 200
    artifacts_response = client.get(f"/api/v1/drawings/{drawing_id}/preprocessing")
    assert artifacts_response.json()["artifacts"][0]["id"] == previous_artifact["id"]
