"""Authenticated internal worker. It is not a client-facing API."""
from __future__ import annotations

import asyncio
import hmac
import io
import math
import os
import re
import secrets
from pathlib import Path
from typing import Annotated

import pymupdf as fitz
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from .bodhan import BodhanIndicOCR, OCRNotConfigured
from .exporter import ExportConfigurationError, generate_documents
from .document_model import document_to_dict, parse_bodhan_output

MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_MB", "15")) * 1024 * 1024
MAX_PDF_PAGES = int(os.getenv("MAX_PDF_PAGES", "20"))
MAX_IMAGE_PIXELS = int(os.getenv("MAX_IMAGE_PIXELS", "30000000"))
MAX_TOTAL_PDF_PIXELS = int(os.getenv("MAX_TOTAL_PDF_PIXELS", "60000000"))
OCR_CONCURRENCY = 1  # Keep one model inference active until hardware-specific load tests pass.
WORKER_TOKEN = os.getenv("OCR_WORKER_TOKEN", "")
OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", "./storage/generated")).resolve()

app = FastAPI(title="Internal OCR Worker", docs_url=None, redoc_url=None, openapi_url=None)
ocr_engine = BodhanIndicOCR()
# A single GPU model instance is not assumed to be thread-safe. Default to one
# inference request at a time; deployments may raise this only after load tests.
ocr_semaphore = asyncio.Semaphore(OCR_CONCURRENCY)


def authorize(authorization: str | None) -> None:
    if not WORKER_TOKEN:
        raise HTTPException(status_code=503, detail="Internal worker authentication is not configured.")
    match = re.fullmatch(r"Bearer\s+(.+)", authorization or "", flags=re.IGNORECASE)
    supplied = match.group(1).strip() if match else ""
    if not supplied or not hmac.compare_digest(supplied, WORKER_TOKEN):
        raise HTTPException(status_code=401, detail="Unauthorized")


@app.get("/health")
def health() -> dict[str, str]:
    # Does not reveal model path, credentials, or detailed host information.
    return {"status": "ok"}


def _images_from_upload(raw: bytes, filename: str, content_type: str) -> list[Image.Image]:
    if not raw or len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Upload is empty or exceeds configured size limit.")
    # Trust the file signature/decoder, not the caller-controlled filename or MIME.
    is_pdf = raw.startswith(b"%PDF-") or b"%PDF-" in raw[:1024]
    if is_pdf:
        if content_type != "application/pdf":
            raise HTTPException(status_code=415, detail="Declared content type does not match PDF content.")
        pages: list[Image.Image] = []
        try:
            total_pixels = 0
            with fitz.open(stream=raw, filetype="pdf") as document:
                if document.page_count < 1 or document.page_count > MAX_PDF_PAGES:
                    raise HTTPException(status_code=413, detail="PDF page count exceeds configured limit.")
                for page in document:
                    rect = page.rect
                    estimated_pixels = math.ceil(rect.width * 1.5) * math.ceil(rect.height * 1.5)
                    if estimated_pixels < 1 or estimated_pixels > MAX_IMAGE_PIXELS:
                        raise HTTPException(status_code=413, detail="A PDF page exceeds the configured render pixel limit.")
                    total_pixels += estimated_pixels
                    if total_pixels > MAX_TOTAL_PDF_PIXELS:
                        raise HTTPException(status_code=413, detail="The PDF exceeds the configured total render pixel budget.")
                    pix = page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5), alpha=False)
                    with Image.open(io.BytesIO(pix.tobytes("png"))) as rendered:
                        pages.append(rendered.convert("RGB"))
            return pages
        except HTTPException:
            for page_image in pages:
                page_image.close()
            raise
        except Exception as exc:
            for page_image in pages:
                page_image.close()
            raise HTTPException(status_code=415, detail="Invalid or unsupported PDF.") from exc
    if content_type not in {"image/jpeg", "image/png"}:
        raise HTTPException(status_code=415, detail="Only JPEG, PNG, and PDF inputs are supported.")
    try:
        with Image.open(io.BytesIO(raw)) as probe:
            detected_format = probe.format
            probe.verify()
        expected_format = {"image/jpeg": "JPEG", "image/png": "PNG"}[content_type]
        if detected_format != expected_format:
            raise HTTPException(status_code=415, detail="Declared content type does not match image content.")
        with Image.open(io.BytesIO(raw)) as source:
            if source.width * source.height > MAX_IMAGE_PIXELS:
                raise HTTPException(status_code=413, detail="Image dimensions exceed configured limit.")
            return [source.convert("RGB")]
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError) as exc:
        raise HTTPException(status_code=415, detail="Invalid image file.") from exc


@app.post("/internal/ocr")
async def run_ocr(
    file: Annotated[UploadFile, File()],
    authorization: Annotated[str | None, Header()] = None,
    original_filename: Annotated[str, Form()] = "upload",
    content_type: Annotated[str, Form()] = "application/octet-stream",
) -> dict:
    authorize(authorization)
    images: list[Image.Image] = []
    pages = []
    try:
        raw = await file.read(MAX_UPLOAD_BYTES + 1)
        images = _images_from_upload(raw, original_filename, content_type)
        async with ocr_semaphore:
            for index, image in enumerate(images, start=1):
                pages.append({
                    "page": index,
                    **(lambda result: {**result, "document": document_to_dict(parse_bodhan_output(result["text"], result.get("blocks"), page_number=index))})(
                        await run_in_threadpool(ocr_engine.recognize, image, image_label=f"page-{index}")
                    ),
                })
    except HTTPException:
        # Preserve upload validation status codes while still running cleanup.
        raise
    except OCRNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        # Avoid returning model internals or uploaded content to the caller.
        raise HTTPException(status_code=500, detail=f"OCR processing failed ({type(exc).__name__}).") from exc
    finally:
        # Release decoded page buffers and the request upload on every exit path.
        for image in images:
            image.close()
        await file.close()
    combined_document = {
        "schema_version": "1.0",
        "source_format": "bodhan-blocks",
        "review_required": True,
        "pages": [
            page_document
            for page_result in pages
            for page_document in page_result["document"]["pages"]
        ],
    }
    return {
        "conversion_id": secrets.token_urlsafe(18),
        "status": "review_required",
        "pages": pages,
        "document": combined_document,
        "review_required": True,
    }


class ExportRequest(BaseModel):
    text: str | None = Field(default=None, max_length=200000)
    document: dict | None = None
    formats: list[str] = Field(min_length=1)
    approved: bool


@app.post("/internal/export")
def export_documents(
    payload: ExportRequest,
    authorization: Annotated[str | None, Header()] = None,
) -> dict:
    authorize(authorization)
    if payload.approved is not True:
        raise HTTPException(status_code=422, detail="Explicit text approval is required.")
    if payload.document is None and (payload.text is None or not payload.text.strip()):
        raise HTTPException(status_code=422, detail="Approved text or a structured document is required.")
    formats = set(payload.formats)
    if not formats or not formats.issubset({"pdf", "docx"}):
        raise HTTPException(status_code=422, detail="Formats must contain pdf and/or docx.")
    try:
        files = generate_documents(payload.document if payload.document is not None else payload.text or "", payload.formats)
    except ExportConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Document generation failed ({type(exc).__name__}).") from exc
    return {"status": "generated", "files": files}
