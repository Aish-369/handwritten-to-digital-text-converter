"""Canonical, JSON-serializable document model for reviewed OCR output.

This parser converts only explicit table structures (HTML table elements or
Markdown tables with a valid separator row). A pipe in ordinary prose is never
enough to create a table. It does not execute or render source HTML.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from html.parser import HTMLParser
import re
from typing import Any


@dataclass
class Cell:
    text: str
    row_span: int = 1
    col_span: int = 1
    is_header: bool = False
    confidence: float | None = None


@dataclass
class Table:
    rows: list[list[Cell]]
    bbox: list[float] | None = None
    confidence: float | None = None


@dataclass
class Block:
    type: str
    text: str | None = None
    level: int | None = None
    list_type: str | None = None
    items: list[str] = field(default_factory=list)
    table: Table | None = None
    bbox: list[float] | None = None
    confidence: float | None = None


@dataclass
class Page:
    page_number: int
    blocks: list[Block]


@dataclass
class Document:
    schema_version: str
    pages: list[Page]
    source_format: str = "ocr-markdown"
    review_required: bool = True


def _split_markdown_row(line: str) -> list[str]:
    value = line.strip()
    if value.startswith("|"):
        value = value[1:]
    if value.endswith("|") and not value.endswith("\\|"):
        value = value[:-1]
    cells: list[str] = []
    current: list[str] = []
    escaped = False
    for char in value:
        if char == "|" and not escaped:
            cells.append("".join(current).strip())
            current = []
        else:
            current.append(char)
        escaped = (char == "\\" and not escaped)
        if char != "\\":
            escaped = False
    cells.append("".join(current).strip())
    return cells


def _is_separator(line: str) -> bool:
    cells = _split_markdown_row(line)
    return len(cells) >= 2 and all(
        re.fullmatch(r":?-{3,}:?", cell.replace(" ", "")) for cell in cells
    )


class _SafeTableParser(HTMLParser):
    """Extract table semantics only; all other HTML is retained as text."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[Table] = []
        self._table_rows: list[list[Cell]] | None = None
        self._row: list[Cell] | None = None
        self._cell_text: list[str] | None = None
        self._cell_header = False
        self._row_span = 1
        self._col_span = 1
        self._outside_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_map = dict(attrs)
        tag = tag.lower()
        if tag == "table":
            if self._table_rows is None:
                self._table_rows = []
            return
        if tag == "br" and self._cell_text is not None:
            self._cell_text.append("\n")
            return
        if self._table_rows is None:
            return
        if tag == "tr":
            self._row = []
        elif tag in {"td", "th"} and self._row is not None:
            self._cell_text = []
            self._cell_header = tag == "th"
            for key, target in (("rowspan", "_row_span"), ("colspan", "_col_span")):
                raw = attrs_map.get(key)
                try:
                    parsed = int(raw or "1")
                except ValueError:
                    parsed = 1
                setattr(self, target, max(1, min(parsed, 32)))

    def handle_data(self, data: str) -> None:
        if self._cell_text is not None:
            self._cell_text.append(data)
        elif self._table_rows is None:
            self._outside_text.append(data)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in {"td", "th"} and self._cell_text is not None and self._row is not None:
            self._row.append(Cell(
                text="".join(self._cell_text),
                row_span=self._row_span,
                col_span=self._col_span,
                is_header=self._cell_header,
            ))
            self._cell_text = None
            self._row_span = self._col_span = 1
        elif tag == "tr" and self._row is not None and self._table_rows is not None:
            self._table_rows.append(self._row)
            self._row = None
        elif tag == "table" and self._table_rows is not None:
            if self._table_rows:
                self.tables.append(Table(rows=self._table_rows))
            self._table_rows = None


def _parse_html_table(lines: list[str]) -> tuple[Table | None, int]:
    parser = _SafeTableParser()
    consumed = 0
    in_table = False
    for line in lines:
        if not in_table and re.search(r"<table\b", line, re.IGNORECASE):
            in_table = True
        if in_table:
            parser.feed(line)
            consumed += 1
            if re.search(r"</table\s*>", line, re.IGNORECASE):
                break
    if not in_table:
        return None, 0
    parser.close()
    if parser.tables:
        return parser.tables[0], consumed
    return None, consumed


def parse_ocr_text(text: str, page_number: int = 1) -> Document:
    """Parse model output into canonical blocks without guessing table boundaries."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    blocks: list[Block] = []
    paragraph: list[str] = []

    def flush_paragraph() -> None:
        if paragraph:
            value = "\n".join(paragraph)
            if value.strip():
                blocks.append(Block(type="paragraph", text=value))
            paragraph.clear()

    index = 0
    while index < len(lines):
        line = lines[index]
        if re.search(r"<table\b", line, re.IGNORECASE):
            flush_paragraph()
            table, consumed = _parse_html_table(lines[index:])
            if table is not None:
                blocks.append(Block(type="table", table=table))
                index += max(consumed, 1)
                continue
            # Malformed table markup is not silently discarded or executed.
            paragraph.append(line)
            index += 1
            continue

        if index + 1 < len(lines) and "|" in line and _is_separator(lines[index + 1]):
            flush_paragraph()
            header = _split_markdown_row(line)
            rows = [[Cell(text=value, is_header=True) for value in header]]
            index += 2
            while index < len(lines) and "|" in lines[index] and lines[index].strip():
                values = _split_markdown_row(lines[index])
                if len(values) == len(header):
                    rows.append([Cell(text=value) for value in values])
                    index += 1
                else:
                    break
            blocks.append(Block(type="table", table=Table(rows=rows)))
            continue

        heading = re.match(r"^(#{1,6})\s+(.*)$", line)
        if heading:
            flush_paragraph()
            blocks.append(Block(type="heading", text=heading.group(2), level=len(heading.group(1))))
        elif re.match(r"^\s*[-*+]\s+", line):
            flush_paragraph()
            blocks.append(Block(
                type="list_item",
                text=re.sub(r"^\s*[-*+]\s+", "", line),
                list_type="bullet",
            ))
        elif re.match(r"^\s*\d+[.)]\s+", line):
            flush_paragraph()
            blocks.append(Block(
                type="list_item",
                text=re.sub(r"^\s*\d+[.)]\s+", "", line),
                list_type="ordered",
            ))
        elif line.strip():
            paragraph.append(line)
        else:
            flush_paragraph()
        index += 1

    flush_paragraph()
    return Document(
        schema_version="1.0",
        pages=[Page(page_number=page_number, blocks=blocks)],
    )


def parse_bodhan_output(markdown: str, blocks: list[Any] | None, page_number: int = 1) -> Document:
    """Build canonical blocks from Bodhan's actual per-layout-block JSON when available.

    Bodhan marks table regions with label='Table' and supplies bbox_xyxy/confidence.
    Only a table region whose recognized text contains explicit HTML/Markdown cell
    structure becomes an editable table. A table-labelled region without cells is
    retained as a table_candidate for human structuring; rows and columns are never
    guessed from plain text.
    """
    if not blocks:
        return parse_ocr_text(markdown, page_number=page_number)

    canonical: list[Block] = []
    for raw in sorted(blocks, key=lambda item: int(
        item.get("order", 0) if isinstance(item, dict) else getattr(item, "order", 0)
    )):
        if isinstance(raw, dict):
            get = raw.get
        else:
            get = lambda key, default=None: getattr(raw, key, default)
        label = str(get("label", ""))
        block_text = get("text", "")
        block_text = block_text if isinstance(block_text, str) else ""
        bbox = get("bbox_xyxy", None)
        if not isinstance(bbox, list) or len(bbox) != 4:
            bbox = None
        else:
            bbox = [float(value) for value in bbox]
        try:
            confidence = float(get("conf", 0.0))
        except (TypeError, ValueError):
            confidence = None

        if label.casefold() == "table":
            parsed = parse_ocr_text(block_text, page_number=page_number)
            table_blocks = [item for item in parsed.pages[0].blocks if item.type == "table" and item.table]
            if len(table_blocks) == 1:
                table_block = table_blocks[0]
                table_block.bbox = bbox
                table_block.confidence = confidence
                table_block.table.bbox = bbox
                table_block.table.confidence = confidence
                canonical.append(table_block)
            else:
                canonical.append(Block(
                    type="table_candidate",
                    text=block_text,
                    bbox=bbox,
                    confidence=confidence,
                ))
            continue

        if not block_text.strip():
            continue
        if label in {"Title", "Section-title", "Sub-section-title", "Sub-sub-section-title", "Chapter-title"}:
            canonical.append(Block(type="heading", text=block_text, level=1, bbox=bbox, confidence=confidence))
        elif label == "List":
            canonical.append(Block(type="list_item", text=block_text, bbox=bbox, confidence=confidence))
        else:
            canonical.append(Block(type="paragraph", text=block_text, bbox=bbox, confidence=confidence))

    return Document(
        schema_version="1.0",
        pages=[Page(page_number=page_number, blocks=canonical)],
        source_format="bodhan-blocks",
    )


def document_to_dict(document: Document) -> dict[str, Any]:
    return asdict(document)
