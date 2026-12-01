from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_does_not_require_worker_token():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ocr_requires_authentication():
    response = client.post("/internal/ocr", files={"file": ("sample.png", b"not-an-image", "image/png")})
    assert response.status_code in {401, 503}


def test_export_requires_authentication():
    response = client.post("/internal/export", json={
        "text": "नमस्कार",
        "formats": ["docx"],
        "approved": True,
    })
    assert response.status_code in {401, 503}

def test_export_rejects_unapproved_text(monkeypatch):
    monkeypatch.setattr("app.main.WORKER_TOKEN", "test-secret")
    response = client.post(
        "/internal/export",
        headers={"Authorization": "Bearer test-secret"},
        json={"text": "नमस्कार", "formats": ["docx"], "approved": False},
    )
    assert response.status_code == 422


def test_export_generates_editable_docx(monkeypatch):
    from io import BytesIO
    from docx import Document

    monkeypatch.setattr("app.main.WORKER_TOKEN", "test-secret")
    response = client.post(
        "/internal/export",
        headers={"Authorization": "Bearer test-secret"},
        json={"text": "नमस्कार\nही चाचणी आहे", "formats": ["docx"], "approved": True},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "generated"
    assert payload["files"][0]["format"] == "docx"
    import base64
    doc = Document(BytesIO(base64.b64decode(payload["files"][0]["content_base64"])))
    assert [p.text for p in doc.paragraphs] == ["नमस्कार", "ही चाचणी आहे"]


def test_pdf_export_requires_explicit_unicode_font(monkeypatch, tmp_path):
    monkeypatch.setenv("PDF_FONT_PATH", str(tmp_path / "missing.ttf"))
    from app.exporter import ExportConfigurationError, generate_documents
    import pytest

    with pytest.raises(ExportConfigurationError):
        generate_documents("नमस्कार", ["pdf"])


def test_pdf_total_render_pixel_budget_is_enforced(monkeypatch):
    import fitz

    monkeypatch.setattr("app.main.WORKER_TOKEN", "test-secret")
    pdf = fitz.open()
    for _ in range(7):
        pdf.new_page(width=2000, height=2000)
    raw = pdf.tobytes()
    pdf.close()
    response = client.post(
        "/internal/ocr",
        headers={"Authorization": "Bearer test-secret"},
        data={"original_filename": "large-pages.pdf", "content_type": "application/pdf"},
        files={"file": ("large-pages.pdf", raw, "application/pdf")},
    )
    assert response.status_code == 413
    assert "total render pixel budget" in response.json()["detail"]
