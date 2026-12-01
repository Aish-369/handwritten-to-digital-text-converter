from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setattr(main, "WORKER_TOKEN", "worker-test-token")
    return TestClient(main.app)


def auth():
    return {"Authorization": "Bearer worker-test-token"}


def test_health_is_liveness_only(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_internal_ocr_requires_worker_token(client):
    response = client.post(
        "/internal/ocr",
        files={"file": ("page.png", b"not-an-image", "image/png")},
        data={"original_filename": "page.png", "content_type": "image/png"},
    )
    assert response.status_code == 401


def test_internal_ocr_rejects_invalid_image(client):
    response = client.post(
        "/internal/ocr",
        headers=auth(),
        files={"file": ("page.png", b"not-an-image", "image/png")},
        data={"original_filename": "page.png", "content_type": "image/png"},
    )
    assert response.status_code == 415


def test_internal_ocr_reports_unconfigured_model(client, monkeypatch):
    image = io.BytesIO()
    from PIL import Image
    Image.new("RGB", (8, 8), "white").save(image, format="PNG")
    image.seek(0)

    def not_configured(*args, **kwargs):
        raise main.OCRNotConfigured("model unavailable")

    monkeypatch.setattr(main.ocr_engine, "recognize", not_configured)
    response = client.post(
        "/internal/ocr",
        headers=auth(),
        files={"file": ("page.png", image.getvalue(), "image/png")},
        data={"original_filename": "page.png", "content_type": "image/png"},
    )
    assert response.status_code == 503


def test_export_requires_worker_token(client):
    response = client.post(
        "/internal/export",
        json={"text": "Approved text", "formats": ["docx"], "approved": True},
    )
    assert response.status_code == 401


def test_export_requires_explicit_approval(client):
    response = client.post(
        "/internal/export",
        headers=auth(),
        json={"text": "Unreviewed text", "formats": ["docx"], "approved": False},
    )
    assert response.status_code == 422


def test_export_rejects_unknown_format(client):
    response = client.post(
        "/internal/export",
        headers=auth(),
        json={"text": "Approved text", "formats": ["txt"], "approved": True},
    )
    assert response.status_code == 422


def test_export_returns_generated_docx(client, monkeypatch):
    monkeypatch.setattr(
        main,
        "generate_documents",
        lambda text, formats: [{
            "format": "docx",
            "filename": "documind-output.docx",
            "mime_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "content_base64": "dGVzdA==",
        }],
    )
    response = client.post(
        "/internal/export",
        headers=auth(),
        json={"text": "मान्य मजकूर", "formats": ["docx"], "approved": True},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "generated"
    assert response.json()["files"][0]["format"] == "docx"
