from __future__ import annotations

from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image


def _png_bytes() -> bytes:
    buffer = BytesIO()
    image = Image.new("RGB", (640, 480), "white")
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_upload_png_creates_record_and_thumbnail(client: TestClient) -> None:
    response = client.post(
        "/api/v1/uploads",
        files={"file": ("bracket.png", _png_bytes(), "image/png")},
    )

    assert response.status_code == 201
    drawing = response.json()
    assert drawing["original_filename"] == "bracket.png"
    assert drawing["file_extension"] == "png"
    assert drawing["file_size_bytes"] > 0
    assert drawing["thumbnail_url"].endswith("/thumbnail")

    thumbnail_response = client.get(drawing["thumbnail_url"])
    assert thumbnail_response.status_code == 200
    assert thumbnail_response.headers["content-type"].startswith("image/png")

    list_response = client.get("/api/v1/uploads")
    assert list_response.status_code == 200
    assert list_response.json()["items"][0]["id"] == drawing["id"]


def test_upload_rejects_file_with_disguised_extension(client: TestClient) -> None:
    response = client.post(
        "/api/v1/uploads",
        files={"file": ("fake.png", b"%PDF-1.7 fake payload", "image/png")},
    )

    assert response.status_code == 400
    assert "does not match" in response.json()["detail"]


def test_same_file_can_be_uploaded_more_than_once(client: TestClient) -> None:
    payload = _png_bytes()
    first = client.post(
        "/api/v1/uploads",
        files={"file": ("repeatable.png", payload, "image/png")},
    )
    second = client.post(
        "/api/v1/uploads",
        files={"file": ("repeatable.png", payload, "image/png")},
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] != second.json()["id"]
