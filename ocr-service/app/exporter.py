"""Generate searchable PDF and native editable DOCX from canonical OCR blocks."""
from __future__ import annotations

import base64
import io
import os
from pathlib import Path
from typing import Any

from docx import Document as WordDocument
from docx.shared import Cm, Pt
from docx.oxml.ns import qn

from .document_model import Document, parse_ocr_text


class ExportConfigurationError(RuntimeError):
    """Raised when a requested output cannot be generated safely."""


def _coerce_document(source: str | dict[str, Any] | Document) -> Document:
    if isinstance(source, Document):
        return source
    if isinstance(source, str):
        return parse_ocr_text(source)
    if not isinstance(source, dict) or source.get("schema_version") != "1.0":
        raise ValueError("A schema_version 1.0 structured document or text is required.")
    try:
        pages = source["pages"]
        if not isinstance(pages, list) or not pages:
            raise ValueError("Structured document must contain at least one page.")
        # Re-parse the JSON structure into the canonical dataclasses. Explicitly
        # validate types and span ranges; never accept arbitrary HTML as markup.
        from .document_model import Block, Cell, Page, Table
        parsed_pages = []
        for page in pages:
            page_number = int(page["page_number"])
            blocks = []
            for block in page["blocks"]:
                kind = block["type"]
                if kind == "table_candidate":
                    raise ValueError("A detected table region still needs human cell/row structuring before export.")
                if kind in {"paragraph", "heading", "list_item"}:
                    value = block.get("text")
                    if not isinstance(value, str):
                        raise ValueError("Text blocks must contain string text.")
                    list_type = block.get("list_type")
                    if kind == "list_item" and list_type not in {None, "bullet", "ordered"}:
                        raise ValueError("List item list_type must be bullet or ordered.")
                    blocks.append(Block(
                        type=kind,
                        text=value,
                        level=block.get("level"),
                        list_type=list_type,
                        bbox=block.get("bbox"),
                        confidence=block.get("confidence"),
                    ))
                elif kind == "table":
                    table_data = block.get("table") or {}
                    rows = table_data.get("rows")
                    if not isinstance(rows, list) or not rows:
                        raise ValueError("Table blocks must contain at least one row.")
                    cells = []
                    for row in rows:
                        if not isinstance(row, list) or not row:
                            raise ValueError("Table rows must contain cells.")
                        cell_row = []
                        for cell in row:
                            value = cell.get("text")
                            if not isinstance(value, str):
                                raise ValueError("Table cell text must be a string.")
                            row_span = int(cell.get("row_span", 1))
                            col_span = int(cell.get("col_span", 1))
                            if not (1 <= row_span <= 32 and 1 <= col_span <= 32):
                                raise ValueError("Table cell spans must be between 1 and 32.")
                            cell_row.append(Cell(
                                text=value,
                                row_span=row_span,
                                col_span=col_span,
                                is_header=bool(cell.get("is_header", False)),
                                confidence=cell.get("confidence"),
                            ))
                        cells.append(cell_row)
                    blocks.append(Block(type="table", table=Table(rows=cells, bbox=table_data.get("bbox"))))
                else:
                    raise ValueError(f"Unsupported document block type: {kind}")
            parsed_pages.append(Page(page_number=page_number, blocks=blocks))
        return Document(schema_version="1.0", pages=parsed_pages)
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ValueError(f"Invalid structured document: {exc}") from exc


def _parse_blocks(text: str) -> list[tuple[str, Any]]:
    """Compatibility adapter for older tests/callers; canonical data stays typed."""
    parsed = parse_ocr_text(text)
    blocks: list[tuple[str, Any]] = []
    for block in _iter_blocks(parsed):
        if block.type == "table" and block.table is not None:
            blocks.append(("table", [[cell.text for cell in row] for row in block.table.rows]))
        elif block.text is not None:
            blocks.append(("text", block.text))
    return blocks


def _iter_blocks(document: Document):
    """Yield blocks in source order, inserting explicit page-boundary markers."""
    from .document_model import Block

    for page_index, page in enumerate(document.pages):
        if page_index:
            yield Block(type="page_break")
        for block in page.blocks:
            yield block


def _set_run_font(run: Any, font_name: str, size: int | None = None, bold: bool = False) -> None:
    run.font.name = font_name
    if size is not None:
        run.font.size = Pt(size)
    run.bold = bold
    run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:cs"), font_name)
    for text_node in run._element.xpath(".//w:t"):
        if text_node.text and (text_node.text[:1].isspace() or text_node.text[-1:].isspace()):
            text_node.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")


def _table_column_count(rows: list[list[Any]]) -> int:
    """Calculate the true grid width, accounting for row-spans from prior rows."""
    row_count = len(rows)
    occupied: set[tuple[int, int]] = set()
    col_count = 0
    for row_index, row in enumerate(rows):
        col_index = 0
        for cell in row:
            row_span = int(cell.row_span)
            col_span = int(cell.col_span)
            if not (1 <= row_span <= 32 and 1 <= col_span <= 32):
                raise ValueError("Table cell spans must be between 1 and 32.")
            while (row_index, col_index) in occupied:
                col_index += 1
            end_row = row_index + row_span - 1
            end_col = col_index + col_span - 1
            if end_row >= row_count:
                raise ValueError("Merged cell span exceeds the table grid.")
            if any((rr, cc) in occupied for rr in range(row_index, end_row + 1) for cc in range(col_index, end_col + 1)):
                raise ValueError("Overlapping merged table cells are not supported.")
            for rr in range(row_index, end_row + 1):
                for cc in range(col_index, end_col + 1):
                    occupied.add((rr, cc))
            col_count = max(col_count, end_col + 1)
            col_index = end_col + 1
    if col_count < 1 or col_count > 128:
        raise ValueError("Table dimensions are invalid or exceed supported limits.")
    return col_count


def _docx_bytes(document: Document) -> bytes:
    word = WordDocument()
    section = word.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.0)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.0)
    section.right_margin = Cm(2.0)

    font_name = os.getenv("DOCX_FONT_NAME", "Noto Sans Devanagari")
    normal = word.styles["Normal"]
    normal.font.name = font_name
    normal.font.size = Pt(11)
    normal._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:cs"), font_name)

    # Give headings a restrained, consistent document hierarchy.
    for level, size in ((1, 16), (2, 14), (3, 12)):
        style = word.styles[f"Heading {level}"]
        style.font.name = font_name
        style.font.size = Pt(size)
        style.font.bold = True
        style._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:cs"), font_name)

    for block in _iter_blocks(document):
        if block.type == "page_break":
            word.add_page_break()
            continue
        if block.type in {"paragraph", "heading", "list_item"}:
            for line_index, line in enumerate((block.text or "").split("\n")):
                paragraph = word.add_paragraph()
                if block.type == "heading":
                    paragraph.style = f"Heading {min(max(block.level or 1, 1), 6)}"
                elif block.type == "list_item":
                    paragraph.style = "List Number" if block.list_type == "ordered" else "List Bullet"
                run = paragraph.add_run(line)
                _set_run_font(run, font_name)
            continue

        if block.type != "table" or block.table is None:
            continue
        rows = block.table.rows
        row_count = len(rows)
        col_count = _table_column_count(rows)
        if row_count < 1 or col_count < 1 or col_count > 128:
            raise ValueError("Table dimensions are invalid or exceed supported limits.")
        table = word.add_table(rows=row_count, cols=col_count)
        table.style = "Table Grid"
        occupied: set[tuple[int, int]] = set()
        for row_index, row in enumerate(rows):
            col_index = 0
            for cell_data in row:
                while (row_index, col_index) in occupied and col_index < col_count:
                    col_index += 1
                if col_index >= col_count:
                    raise ValueError("Table row contains more cells than its declared grid.")
                if row_index + cell_data.row_span > row_count or col_index + cell_data.col_span > col_count:
                    raise ValueError("Merged cell span exceeds the table grid.")
                end_row = row_index + cell_data.row_span - 1
                end_col = col_index + cell_data.col_span - 1
                if any((r, c) in occupied for r in range(row_index, end_row + 1) for c in range(col_index, end_col + 1)):
                    raise ValueError("Overlapping merged table cells are not supported.")
                target = table.cell(row_index, col_index)
                target.text = cell_data.text
                for paragraph in target.paragraphs:
                    for run in paragraph.runs:
                        _set_run_font(run, font_name, size=10, bold=cell_data.is_header)
                if end_row > row_index or end_col > col_index:
                    target.merge(table.cell(end_row, end_col))
                for r in range(row_index, end_row + 1):
                    for c in range(col_index, end_col + 1):
                        occupied.add((r, c))
                col_index = end_col + 1
        word.add_paragraph()

    output = io.BytesIO()
    word.save(output)
    return output.getvalue()


def _pdf_table_grid(rows: list[list[Any]]) -> tuple[list[list[str]], list[tuple[str, tuple[int, int], tuple[int, int]]]]:
    """Expand structured cells into a rectangular grid and validate merge geometry."""
    row_count = len(rows)
    if row_count < 1:
        raise ValueError("Table dimensions are invalid or exceed supported limits.")
    occupied: set[tuple[int, int]] = set()
    placements: list[tuple[int, int, Any, int, int]] = []
    col_count = 0
    for row_index, row in enumerate(rows):
        col_index = 0
        for cell in row:
            row_span = int(cell.row_span)
            col_span = int(cell.col_span)
            if not (1 <= row_span <= 32 and 1 <= col_span <= 32):
                raise ValueError("Table cell spans must be between 1 and 32.")
            while (row_index, col_index) in occupied:
                col_index += 1
            end_row = row_index + row_span - 1
            end_col = col_index + col_span - 1
            if end_row >= row_count:
                raise ValueError("Merged cell span exceeds the table grid.")
            if any((rr, cc) in occupied for rr in range(row_index, end_row + 1) for cc in range(col_index, end_col + 1)):
                raise ValueError("Overlapping merged table cells are not supported.")
            placements.append((row_index, col_index, cell, end_row, end_col))
            for rr in range(row_index, end_row + 1):
                for cc in range(col_index, end_col + 1):
                    occupied.add((rr, cc))
            col_count = max(col_count, end_col + 1)
            col_index = end_col + 1
    if col_count < 1 or col_count > 128:
        raise ValueError("Table dimensions are invalid or exceed supported limits.")
    grid: list[list[str]] = [["" for _ in range(col_count)] for _ in range(row_count)]
    spans: list[tuple[str, tuple[int, int], tuple[int, int]]] = []
    for row_index, col_index, cell, end_row, end_col in placements:
        grid[row_index][col_index] = cell.text
        if end_row > row_index or end_col > col_index:
            spans.append(("SPAN", (col_index, row_index), (end_col, end_row)))
    return grid, spans


def _pdf_bytes(document: Document) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table as PDFTable, TableStyle
    from xml.sax.saxutils import escape

    configured_path = os.getenv("PDF_FONT_PATH", "").strip()
    font_path = Path(configured_path).expanduser() if configured_path else None
    if font_path is None or not font_path.is_file():
        raise ExportConfigurationError(
            "PDF_FONT_PATH must point to a licensed Unicode TrueType font. Indic shaping must be verified in the target reader."
        )
    font_name = "DocuMindUnicode"
    try:
        if font_name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(font_name, str(font_path), shapable=True))
    except Exception as exc:
        raise ExportConfigurationError("The configured PDF Unicode font could not be loaded.") from exc

    output = io.BytesIO()
    pdf = SimpleDocTemplate(output, pagesize=A4, rightMargin=42, leftMargin=42, topMargin=42, bottomMargin=42)
    body = ParagraphStyle("DocuMindBody", fontName=font_name, fontSize=10.5, leading=16, splitLongWords=1, spaceAfter=6, shaping=1)
    cell_style = ParagraphStyle("DocuMindCell", parent=body, fontSize=9, leading=13, spaceAfter=0)
    story: list[Any] = []
    ordered_list_number = 0

    for block in _iter_blocks(document):
        if block.type == "page_break":
            ordered_list_number = 0
            story.append(PageBreak())
            continue
        if block.type in {"paragraph", "heading", "list_item"}:
            value = block.text or ""
            style = body
            if block.type == "heading":
                ordered_list_number = 0
                style = ParagraphStyle(f"DocuMindHeading{block.level or 1}", parent=body, fontSize=14, leading=18, spaceBefore=8, spaceAfter=6)
            if block.type == "list_item":
                if block.list_type == "ordered":
                    ordered_list_number += 1
                    value = f"{ordered_list_number}. {value}"
                else:
                    ordered_list_number = 0
                    value = "• " + value
            elif block.type != "list_item":
                ordered_list_number = 0
            story.append(Paragraph(escape(value) if value else "&#160;", style))
            continue
        if block.type != "table" or block.table is None:
            continue
        ordered_list_number = 0
        data, spans = _pdf_table_grid(block.table.rows)
        data = [[Paragraph(escape(value), cell_style) if value else "" for value in row] for row in data]
        first_row_is_header = bool(block.table.rows) and all(
            cell.is_header for cell in block.table.rows[0]
        )
        table = PDFTable(
            data,
            repeatRows=1 if first_row_is_header else 0,
            hAlign="LEFT",
            splitByRow=1,
        )
        commands = [
            ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]
        if first_row_is_header:
            commands.append(("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey))
        commands.extend(spans)
        table.setStyle(TableStyle(commands))
        story.extend([table, Spacer(1, 10)])
    pdf.build(story)
    return output.getvalue()


def generate_documents(source: str | dict[str, Any] | Document, formats: list[str]) -> list[dict[str, str]]:
    """Return Base64 artifacts generated from the reviewed structured document."""
    document = _coerce_document(source)
    outputs: list[dict[str, str]] = []
    for fmt in dict.fromkeys(formats):
        if fmt == "docx":
            raw = _docx_bytes(document)
            mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        elif fmt == "pdf":
            raw = _pdf_bytes(document)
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
