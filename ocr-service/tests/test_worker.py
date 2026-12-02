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

def test_bodhan_adapter_uses_snapshot_public_layout_api(monkeypatch):
    from types import SimpleNamespace
    from PIL import Image
    from app.bodhan import BodhanIndicOCR

    adapter = BodhanIndicOCR(model_path="/unused")
    monkeypatch.setattr(adapter, "load", lambda: None)

    calls = {}
    layout_page = SimpleNamespace(markdown=None)

    class FakeLayout:
        def detect(self, image_path):
            from pathlib import Path
            assert Path(image_path).is_file()
            calls["layout_path"] = image_path
            return layout_page

    class FakePipeline:
        def run(self, image_path, layout):
            assert layout is layout_page
            assert image_path == calls["layout_path"]
            calls["pipeline_called"] = True
            return SimpleNamespace(markdown="नमस्कार\nThis is a test.")

    adapter._layout_model = FakeLayout()
    adapter._ocr_pipeline = FakePipeline()

    result = adapter.recognize(Image.new("RGB", (64, 48), "white"))

    assert calls["pipeline_called"] is True
    assert result["text"] == "नमस्कार\nThis is a test."
    assert result["review_required"] is True
    assert result["page_width"] == 64
    assert result["page_height"] == 48



def test_bodhan_adapter_requires_an_explicit_model_path(monkeypatch):
    from app.bodhan import BodhanIndicOCR, OCRNotConfigured
    import pytest

    monkeypatch.delenv("BODHAN_MODEL_PATH", raising=False)
    adapter = BodhanIndicOCR()
    assert adapter.model_path is None
    with pytest.raises(OCRNotConfigured, match="Set BODHAN_MODEL_PATH"):
        adapter.load()


def test_image_upload_returns_independent_rgb_copy():
    from io import BytesIO
    from PIL import Image
    from app.main import _images_from_upload

    source = Image.new("RGB", (12, 10), "white")
    buffer = BytesIO()
    source.save(buffer, format="PNG")
    source.close()

    images = _images_from_upload(buffer.getvalue(), "sample.png", "image/png")
    assert len(images) == 1
    assert images[0].mode == "RGB"
    assert images[0].size == (12, 10)
    images[0].close()



def test_invalid_image_upload_is_closed_and_keeps_validation_status(monkeypatch):
    import pytest
    from fastapi import HTTPException
    from starlette.datastructures import UploadFile

    monkeypatch.setattr("app.main.WORKER_TOKEN", "test-secret")
    closed = []

    async def tracked_close(self):
        closed.append(True)

    def reject_image(*args, **kwargs):
        raise HTTPException(status_code=415, detail="Invalid image file.")

    monkeypatch.setattr(UploadFile, "close", tracked_close)
    monkeypatch.setattr("app.main._images_from_upload", reject_image)

    response = client.post(
        "/internal/ocr",
        headers={"Authorization": "Bearer test-secret"},
        files={"file": ("broken.png", b"not-an-image", "image/png")},
        data={"original_filename": "broken.png", "content_type": "image/png"},
    )

    assert response.status_code == 415
    assert response.json()["detail"] == "Invalid image file."
    assert closed
