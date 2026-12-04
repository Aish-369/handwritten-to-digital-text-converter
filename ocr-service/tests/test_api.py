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



def test_export_accepts_canonical_structured_document(client, monkeypatch):
    captured = {}
    def fake_generate(source, formats):
        captured["source"] = source
        captured["formats"] = formats
        return [{
            "format": "docx",
            "filename": "documind-output.docx",
            "mime_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "content_base64": "dGVzdA==",
        }]

    monkeypatch.setattr(main, "generate_documents", fake_generate)
    structured = {
        "schema_version": "1.0",
        "pages": [{
            "page_number": 1,
            "blocks": [{
                "type": "table",
                "table": {"rows": [[
                    {"text": "नाव", "is_header": True},
                    {"text": "गुण", "is_header": True}
                ], [
                    {"text": "अमित"},
                    {"text": "90"}
                ]]}
            }]
        }]
    }
    response = client.post(
        "/internal/export",
        headers=auth(),
        json={"document": structured, "formats": ["docx"], "approved": True},
    )
    assert response.status_code == 200
    assert captured["source"] == structured
    assert captured["formats"] == ["docx"]



def test_ocr_response_contains_combined_ordered_structured_pages(client, monkeypatch):
    from PIL import Image

    monkeypatch.setattr(
        main,
        "_images_from_upload",
        lambda raw, filename, content_type: [
            Image.new("RGB", (8, 8), "white"),
            Image.new("RGB", (8, 8), "white"),
        ],
    )
    monkeypatch.setattr(
        main.ocr_engine,
        "recognize",
        lambda image, image_label: {
            "text": f"recognized {image_label}",
            "source": "test-adapter",
            "review_required": True,
            "page_width": 8,
            "page_height": 8,
        },
    )
    response = client.post(
        "/internal/ocr",
        headers=auth(),
        data={"original_filename": "two-pages.pdf", "content_type": "application/pdf"},
        files={"file": ("two-pages.pdf", b"%PDF-1.7 test", "application/pdf")},
    )
    assert response.status_code == 200
    payload = response.json()
    assert [page["page"] for page in payload["pages"]] == [1, 2]
    assert [page["page_number"] for page in payload["document"]["pages"]] == [1, 2]
    assert [
        page["blocks"][0]["text"] for page in payload["document"]["pages"]
    ] == ["recognized page-1", "recognized page-2"]
