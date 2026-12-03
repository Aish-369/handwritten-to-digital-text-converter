"""Unicode-aware document generation for human-approved OCR text."""
from __future__ import annotations

import base64
import io
import os
import re
from pathlib import Path
from typing import Any

from docx import Document
from docx.shared import Cm, Pt
from docx.oxml.ns import qn


class ExportConfigurationError(RuntimeError):
    """Raised when a requested output cannot be generated safely."""


def _parse_blocks(text: str) -> list[tuple[str, Any]]:
    """Parse plain paragraphs and simple pipe-delimited Markdown tables.

    Bodhan's Markdown is retained as source text until human review. This parser
    only changes document layout; it never rewrites cell contents.
    """
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    blocks: list[tuple[str, Any]] = []
    paragraph: list[str] = []
    table_rows: list[list[str]] = []

    def flush_paragraph() -> None:
        if paragraph:
            value = "\n".join(paragraph)
            if value.strip():
                # Preserve approved leading/trailing spaces and line content.
                # Only blank separator lines are layout, not document text.
                blocks.append(("text", value))
            paragraph.clear()

    def flush_table() -> None:
        if table_rows:
            blocks.append(("table", table_rows.copy()))
            table_rows.clear()

    def split_row(line: str) -> list[str]:
        value = line.strip().strip("|")
        return [cell.strip() for cell in value.split("|")]

    def is_table_row(line: str) -> bool:
        return "|" in line and len(split_row(line)) >= 2

    def is_separator(line: str) -> bool:
        cells = split_row(line)
        return len(cells) >= 2 and all(
            re.fullmatch(r":?-{3,}:?", cell.replace(" ", "")) for cell in cells
        )

    index = 0
    while index < len(lines):
        line = lines[index]
        if is_table_row(line):
            flush_paragraph()
            row = split_row(line)
            if is_separator(line):
                index += 1
                continue
            table_rows.append(row)
            index += 1
            continue
        flush_table()
        if line.strip():
            paragraph.append(line)
        else:
            flush_paragraph()
        index += 1

    flush_table()
    flush_paragraph()
    return blocks


def _set_cell_font(cell: Any, font_name: str, size: int, bold: bool = False) -> None:
    for paragraph in cell.paragraphs:
        for run in paragraph.runs:
            run.font.name = font_name
            run.font.size = Pt(size)
            run.bold = bold
            run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:cs"), font_name)


def _docx_bytes(text: str) -> bytes:
    document = Document()
    section = document.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.0)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.0)
    section.right_margin = Cm(2.0)

    font_name = os.getenv("DOCX_FONT_NAME", "Noto Sans Devanagari")
    normal = document.styles["Normal"]
    normal.font.name = font_name
    normal.font.size = Pt(11)
    normal._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:cs"), font_name)

    for kind, content in _parse_blocks(text):
        if kind == "text":
            for line in content.split("\n"):
                paragraph = document.add_paragraph(line)
                for run in paragraph.runs:
                    run.font.name = font_name
                    run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:cs"), font_name)
        else:
            column_count = max(len(row) for row in content)
            table = document.add_table(rows=0, cols=column_count)
            table.style = "Table Grid"
            for row_index, row in enumerate(content):
                cells = table.add_row().cells
                for col_index in range(column_count):
                    cells[col_index].text = row[col_index] if col_index < len(row) else ""
                    _set_cell_font(cells[col_index], font_name, 10, bold=(row_index == 0))
            document.add_paragraph()

    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def _pdf_bytes(text: str) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape

    font_path = Path(os.getenv("PDF_FONT_PATH", "")).expanduser()
    if not str(font_path) or not font_path.is_file():
        raise ExportConfigurationError(
            "PDF_FONT_PATH must point to a licensed TrueType Unicode font with Devanagari glyphs."
        )
    font_name = "DocuMindUnicode"
    try:
        if font_name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(font_name, str(font_path)))
    except Exception as exc:
        raise ExportConfigurationError("The configured PDF Unicode font could not be loaded.") from exc

    output = io.BytesIO()
    doc = SimpleDocTemplate(
        output, pagesize=A4, rightMargin=42, leftMargin=42, topMargin=42, bottomMargin=42
    )
    body = ParagraphStyle(
        "DocuMindBody", fontName=font_name, fontSize=10.5, leading=16,
        wordWrap="CJK", splitLongWords=1, spaceAfter=6,
    )
    cell_style = ParagraphStyle(
        "DocuMindTableCell", parent=body, fontSize=9, leading=13, spaceAfter=0
    )
    story: list[Any] = []

    for kind, content in _parse_blocks(text):
        if kind == "text":
            for line in content.split("\n"):
                story.append(Paragraph(escape(line) if line else "&#160;", body))
            story.append(Spacer(1, 4))
            continue

        column_count = max(len(row) for row in content)
        normalized = [
            row + [""] * (column_count - len(row))
            for row in content
        ]
        data = [
            [Paragraph(escape(cell), cell_style) for cell in row]
            for row in normalized
        ]
        table = Table(data, repeatRows=1, hAlign="LEFT")
        table.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
            ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.extend([table, Spacer(1, 10)])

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
