"""Unicode-aware document generation for human-approved OCR text."""
from __future__ import annotations

import base64
import io
import os
from pathlib import Path
from typing import Any

from docx import Document
from docx.shared import Cm, Pt\nfrom docx.oxml.ns import qn


class ExportConfigurationError(RuntimeError):
    """Raised when a requested output cannot be generated safely."""


def _docx_bytes(text: str) -> bytes:
    document = Document()
    section = document.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.0)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.0)
    section.right_margin = Cm(2.0)

    normal = document.styles["Normal"]
    normal.font.name = os.getenv("DOCX_FONT_NAME", "Noto Sans Devanagari")
    normal.font.size = Pt(11)
    # Word uses this property for complex-script/Devanagari runs.
    normal._element.rPr.rFonts.set(
        "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}cs",
        normal.font.name,
    )

    for line in text.splitlines() or [text]:
        document.add_paragraph(line)
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def _pdf_bytes(text: str) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    from xml.sax.saxutils import escape

    font_path = Path(os.getenv("PDF_FONT_PATH", "")).expanduser()
    if not str(font_path) or not font_path.is_file():
        raise ExportConfigurationError(
            "PDF_FONT_PATH must point to a licensed TrueType Unicode font with Devanagari glyphs."
        )
    try:
        pdfmetrics.registerFont(TTFont("DocuMindUnicode", str(font_path)))
    except Exception as exc:
        raise ExportConfigurationError("The configured PDF Unicode font could not be loaded.") from exc

    output = io.BytesIO()
    doc = SimpleDocTemplate(
        output, pagesize=A4, rightMargin=50, leftMargin=50, topMargin=50, bottomMargin=50
    )
    style = ParagraphStyle(
        "DocuMindBody", fontName="DocuMindUnicode", fontSize=11, leading=16,
        wordWrap="CJK", splitLongWords=1, spaceAfter=5,
    )
    story: list[Any] = []
    for line in text.splitlines() or [text]:
        story.append(Paragraph(escape(line) if line else "&#160;", style))
        story.append(Spacer(1, 2))
    doc.build(story)
    return output.getvalue()


def generate_documents(text: str, formats: list[str]) -> list[dict[str, str]]:
    """Return base64-encoded files for the PHP API to forward without a public download route."""
    if not text.strip():
        raise ValueError("Approved text must not be empty.")
    outputs: list[dict[str, str]] = []
    for fmt in dict.fromkeys(formats):
        if fmt == "docx":
            raw = _docx_bytes(text)
            mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        elif fmt == "pdf":
            raw = _pdf_bytes(text)
            mime = "application/pdf"
        else:
            raise ValueError("Unsupported export format.")
        outputs.append({
            "format": fmt,
            "filename": f"documind-output.{fmt}",
            "mime_type": mime,
            "content_base64": base64.b64encode(raw).decode("ascii"),
        })
    return outputs
