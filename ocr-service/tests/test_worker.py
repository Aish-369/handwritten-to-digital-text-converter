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
    import pymupdf as fitz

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



def test_markdown_table_exports_as_real_docx_table():
    import base64
    from io import BytesIO
    from docx import Document
    from app.exporter import generate_documents

    markdown = (
        "विद्यार्थ्यांचे गुण\n\n"
        "| नाव | गुण |\n"
        "| --- | ---: |\n"
        "| अमित | 85 |\n"
        "| नेहा | 90 |\n"
    )
    result = generate_documents(markdown, ["docx"])[0]
    document = Document(BytesIO(base64.b64decode(result["content_base64"])))

    assert len(document.tables) == 1
    assert len(document.tables[0].rows) == 3
    assert [cell.text for cell in document.tables[0].rows[0].cells] == ["नाव", "गुण"]
    assert [cell.text for cell in document.tables[0].rows[1].cells] == ["अमित", "85"]
    assert [cell.text for cell in document.tables[0].rows[2].cells] == ["नेहा", "90"]


def test_markdown_table_parser_preserves_paragraphs_and_cells():
    from app.exporter import _parse_blocks

    blocks = _parse_blocks(
        "शीर्षक\n\n| Name | Marks |\n| --- | --- |\n| Amit | 85 |\n\nसमाप्त"
    )
    assert blocks == [
        ("text", "शीर्षक"),
        ("table", [["Name", "Marks"], ["Amit", "85"]]),
        ("text", "समाप्त"),
    ]

def test_pdf_partial_rendered_pages_are_closed_when_later_page_exceeds_limit(monkeypatch):
    import pymupdf as fitz
    import pytest
    from PIL import Image
    from fastapi import HTTPException
    from app.main import _images_from_upload

    pdf = fitz.open()
    pdf.new_page(width=100, height=100)
    pdf.new_page(width=2000, height=2000)
    raw = pdf.tobytes()
    pdf.close()

    monkeypatch.setattr("app.main.MAX_IMAGE_PIXELS", 100_000)
    original_convert = Image.Image.convert
    original_close = Image.Image.close
    converted_pages = []
    closed_converted_pages = []

    def tracked_convert(image, *args, **kwargs):
        converted = original_convert(image, *args, **kwargs)
        if image.size == (150, 150) and converted.mode == "RGB":
            converted_pages.append(converted)
        return converted

    def tracked_close(image):
        if any(image is page_image for page_image in converted_pages):
            closed_converted_pages.append(image)
        return original_close(image)

    monkeypatch.setattr(Image.Image, "convert", tracked_convert)
    monkeypatch.setattr(Image.Image, "close", tracked_close)

    with pytest.raises(HTTPException) as error:
        _images_from_upload(raw, "two-pages.pdf", "application/pdf")

    assert error.value.status_code == 413
    assert len(converted_pages) == 1
    assert closed_converted_pages == converted_pages



def test_bearer_scheme_is_case_insensitive(monkeypatch):
    monkeypatch.setattr("app.main.WORKER_TOKEN", "test-secret")
    response = client.post(
        "/internal/export",
        headers={"Authorization": "bearer test-secret"},
        json={"text": "नमस्कार", "formats": ["docx"], "approved": True},
    )
    assert response.status_code == 200


def test_image_content_must_match_declared_mime(monkeypatch):
    from io import BytesIO
    from PIL import Image

    monkeypatch.setattr("app.main.WORKER_TOKEN", "test-secret")
    image = Image.new("RGB", (8, 8), "white")
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    image.close()
    response = client.post(
        "/internal/ocr",
        headers={"Authorization": "Bearer test-secret"},
        data={"original_filename": "misleading.jpg", "content_type": "image/jpeg"},
        files={"file": ("misleading.jpg", buffer.getvalue(), "image/jpeg")},
    )
    assert response.status_code == 415
    assert "does not match" in response.json()["detail"]


def test_pdf_signature_must_not_be_declared_as_an_image():
    from fastapi import HTTPException
    import pytest
    from app.main import _images_from_upload

    with pytest.raises(HTTPException) as error:
        _images_from_upload(b"%PDF-1.7 invalid", "scan.png", "image/png")
    assert error.value.status_code == 415


def test_ocr_concurrency_is_fixed_to_one():
    from app.main import OCR_CONCURRENCY

    assert OCR_CONCURRENCY == 1


def test_paragraph_parser_preserves_approved_edge_whitespace():
    from app.exporter import _parse_blocks

    assert _parse_blocks("  first line  \nsecond line  ") == [("text", "  first line  \nsecond line  ")]


def test_docx_export_preserves_approved_paragraph_edge_whitespace():
    import base64
    from io import BytesIO
    from docx import Document
    from app.exporter import generate_documents

    result = generate_documents("  first line  \nsecond line  ", ["docx"])[0]
    document = Document(BytesIO(base64.b64decode(result["content_base64"])))
    assert document.paragraphs[0].text == "  first line  "
    assert document.paragraphs[1].text == "second line  "


def test_docx_export_preserves_source_page_boundaries():
    import base64
    from io import BytesIO
    from docx import Document
    from app.exporter import generate_documents

    structured = {
        "schema_version": "1.0",
        "pages": [
            {"page_number": 1, "blocks": [{"type": "heading", "text": "पहिले पान", "level": 1},
                                             {"type": "paragraph", "text": "पहिल्या पानाचा मजकूर"}]},
            {"page_number": 2, "blocks": [{"type": "heading", "text": "दुसरे पान", "level": 1},
                                             {"type": "paragraph", "text": "दुसऱ्या पानाचा मजकूर"}]},
        ],
    }
    result = generate_documents(structured, ["docx"])[0]
    document = Document(BytesIO(base64.b64decode(result["content_base64"])))

    assert [paragraph.text for paragraph in document.paragraphs if paragraph.text] == [
        "पहिले पान", "पहिल्या पानाचा मजकूर", "दुसरे पान", "दुसऱ्या पानाचा मजकूर"
    ]
    page_breaks = [
        run for paragraph in document.paragraphs
        for run in paragraph._p.xpath(".//w:br[@w:type='page']")
    ]
    assert len(page_breaks) == 1


def test_ordered_and_bulleted_list_types_survive_parsing_and_docx_export():
    import base64
    from io import BytesIO
    from docx import Document
    from app.document_model import parse_ocr_text
    from app.exporter import generate_documents

    parsed = parse_ocr_text("Steps\n1. First\n2. Second\n- Note")
    items = parsed.pages[0].blocks[1:]
    assert [item.list_type for item in items] == ["ordered", "ordered", "bullet"]

    output = generate_documents("1. First\n2. Second\n- Note", ["docx"])[0]
    doc = Document(BytesIO(base64.b64decode(output["content_base64"])))
    list_paragraphs = [p for p in doc.paragraphs if p.style.name.startswith("List")]
    assert [p.style.name for p in list_paragraphs] == ["List Number", "List Number", "List Bullet"]
