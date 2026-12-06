from io import BytesIO
import base64

from docx import Document as WordDocument

from app.document_model import document_to_dict, parse_bodhan_output, parse_ocr_text
from app.exporter import generate_documents


def _table_blocks(document):
    return [block for page in document.pages for block in page.blocks if block.type == "table"]


def test_pipe_in_ordinary_paragraph_is_not_guessed_as_table():
    parsed = parse_ocr_text("A | B is a literal expression.\nvalue | another value")
    assert _table_blocks(parsed) == []
    assert parsed.pages[0].blocks[0].text == "A | B is a literal expression.\nvalue | another value"


def test_markdown_table_requires_separator_and_preserves_cells():
    parsed = parse_ocr_text("Marks\n\n| नाव | गुण |\n| --- | ---: |\n| अमित | 85 |")
    tables = _table_blocks(parsed)
    assert len(tables) == 1
    assert [[cell.text for cell in row] for row in tables[0].table.rows] == [
        ["नाव", "गुण"], ["अमित", "85"]
    ]


def test_pipe_inside_markdown_cell_can_be_escaped():
    parsed = parse_ocr_text("| Expression | Result |\n| --- | --- |\n| A \\| B | literal |")
    table = _table_blocks(parsed)[0].table
    assert table.rows[1][0].text == "A \\| B"


def test_html_table_becomes_structured_cells_without_executing_markup():
    source = (
        "Before\n"
        "<table><thead><tr><th>शीर्षक</th><th>गुण</th></tr></thead>"
        "<tbody><tr><td>अमित</td><td>90</td></tr></tbody></table>\n"
        "After"
    )
    parsed = parse_ocr_text(source)
    assert [block.type for block in parsed.pages[0].blocks] == ["paragraph", "table", "paragraph"]
    table = _table_blocks(parsed)[0].table
    assert [[cell.text for cell in row] for row in table.rows] == [
        ["शीर्षक", "गुण"], ["अमित", "90"]
    ]


def test_html_like_text_without_table_tag_is_preserved_as_text():
    parsed = parse_ocr_text("Literal <b>not a table</b> and <script>alert(1)</script>")
    assert _table_blocks(parsed) == []
    assert parsed.pages[0].blocks[0].text == "Literal <b>not a table</b> and <script>alert(1)</script>"


def test_malformed_html_table_markup_is_not_silently_dropped():
    parsed = parse_ocr_text("<table>\n<tr><td>unfinished")
    assert _table_blocks(parsed) == []
    assert any("<table>" in (block.text or "") for block in parsed.pages[0].blocks)


def test_html_table_spans_are_preserved_in_canonical_model():
    parsed = parse_ocr_text("<table><tr><th rowspan='2'>Name</th><th>Marks</th></tr><tr><td>90</td></tr></table>")
    table = _table_blocks(parsed)[0].table
    assert table.rows[0][0].row_span == 2
    assert table.rows[0][0].is_header is True


def test_canonical_document_exports_native_editable_docx_table():
    parsed = parse_ocr_text("Heading\n\n| Name | Marks |\n| --- | --- |\n| अमित | 90 |")
    canonical = document_to_dict(parsed)
    artifact = generate_documents(canonical, ["docx"])[0]
    word = WordDocument(BytesIO(base64.b64decode(artifact["content_base64"])))
    assert len(word.tables) == 1
    assert len(word.tables[0].rows) == 2
    assert [cell.text for cell in word.tables[0].rows[1].cells] == ["अमित", "90"]


def test_invalid_structured_table_rejected_instead_of_silently_flattened():
    bad = {
        "schema_version": "1.0",
        "pages": [{"page_number": 1, "blocks": [{
            "type": "table",
            "table": {"rows": [[{"text": "bad", "row_span": 99}]]}
        }]}],
    }
    import pytest
    with pytest.raises(ValueError, match="spans"):
        generate_documents(bad, ["docx"])



def test_bodhan_table_layout_block_preserves_bbox_confidence_and_cells():
    parsed = parse_bodhan_output(
        markdown="",
        blocks=[{
            "order": 3,
            "label": "Table",
            "type": "Table",
            "bbox_xyxy": [10.0, 20.0, 300.0, 220.0],
            "conf": 0.91,
            "text": "<table><tr><th>विषय</th><th>गुण</th></tr><tr><td>मराठी</td><td>95</td></tr></table>",
        }],
        page_number=2,
    )
    block = parsed.pages[0].blocks[0]
    assert parsed.pages[0].page_number == 2
    assert block.type == "table"
    assert block.bbox == [10.0, 20.0, 300.0, 220.0]
    assert block.confidence == 0.91
    assert [[cell.text for cell in row] for row in block.table.rows] == [
        ["विषय", "गुण"], ["मराठी", "95"]
    ]


def test_bodhan_table_label_without_cell_markup_becomes_review_candidate():
    parsed = parse_bodhan_output(
        markdown="",
        blocks=[{
            "order": 0,
            "label": "Table",
            "type": "Table",
            "bbox_xyxy": [1, 2, 30, 40],
            "conf": 0.45,
            "text": "Subject Marks Marathi 95",
        }],
    )
    candidate = parsed.pages[0].blocks[0]
    assert candidate.type == "table_candidate"
    assert candidate.text == "Subject Marks Marathi 95"
    assert candidate.bbox == [1.0, 2.0, 30.0, 40.0]
    assert candidate.confidence == 0.45


def test_unresolved_bodhan_table_candidate_cannot_be_exported():
    from app.exporter import generate_documents
    import pytest

    parsed = parse_bodhan_output(
        markdown="",
        blocks=[{
            "order": 0, "label": "Table", "type": "Table",
            "bbox_xyxy": [1, 2, 30, 40], "conf": 0.45,
            "text": "Subject Marks Marathi 95",
        }],
    )
    with pytest.raises(ValueError, match="human cell/row structuring"):
        generate_documents(document_to_dict(parsed), ["docx"])



def test_merge_span_beyond_table_bounds_is_rejected():
    import pytest

    invalid = {
        "schema_version": "1.0",
        "pages": [{
            "page_number": 1,
            "blocks": [{
                "type": "table",
                "table": {"rows": [[{"text": "header", "row_span": 2}, {"text": "value"}]]}
            }]
        }]
    }
    with pytest.raises(ValueError, match="exceeds the table grid"):
        generate_documents(invalid, ["docx"])



def test_docx_export_preserves_supported_rowspan_merge():
    parsed = parse_ocr_text(
        "<table><tr><th rowspan='2'>Name</th><th>Marks</th></tr>"
        "<tr><td>90</td></tr></table>"
    )
    artifact = generate_documents(document_to_dict(parsed), ["docx"])[0]
    word = WordDocument(BytesIO(base64.b64decode(artifact["content_base64"])))
    table = word.tables[0]
    assert table.cell(0, 0).text == "Name"
    assert table.cell(1, 0).text == "Name"
    assert table.cell(0, 1).text == "Marks"
    assert table.cell(1, 1).text == "90"


def test_html_table_br_is_preserved_as_cell_line_break():
    parsed = parse_ocr_text("<table><tr><td>first<br/>second</td></tr></table>")
    assert _table_blocks(parsed)[0].table.rows[0][0].text == "first\nsecond"



def test_pdf_table_grid_places_colspan_cells_in_correct_columns():
    from app.document_model import Cell
    from app.exporter import _pdf_table_grid

    grid, spans = _pdf_table_grid([
        [Cell("wide", col_span=2), Cell("right")],
        [Cell("left"), Cell("middle"), Cell("last")],
    ])
    assert grid == [["wide", "", "right"], ["left", "middle", "last"]]
    assert spans == [("SPAN", (0, 0), (1, 0))]


def test_pdf_table_grid_rejects_rowspan_beyond_page_table():
    from app.document_model import Cell
    from app.exporter import _pdf_table_grid
    import pytest

    with pytest.raises(ValueError, match="exceeds the table grid"):
        _pdf_table_grid([[Cell("merged", row_span=2)]])



def test_pdf_table_grid_accounts_for_rowspan_occupied_columns():
    from app.document_model import Cell
    from app.exporter import _pdf_table_grid

    grid, spans = _pdf_table_grid([
        [Cell("vertical", row_span=2), Cell("top")],
        [Cell("middle"), Cell("right")],
    ])
    assert grid == [["vertical", "top", ""], ["", "middle", "right"]]
    assert spans == [("SPAN", (0, 0), (0, 1))]



def test_docx_table_grid_accounts_for_rowspan_and_following_cells():
    parsed = parse_ocr_text(
        "<table><tr><td rowspan='2'>vertical</td><td>top</td></tr>"
        "<tr><td>middle</td><td>right</td></tr></table>"
    )
    artifact = generate_documents(document_to_dict(parsed), ["docx"])[0]
    word = WordDocument(BytesIO(base64.b64decode(artifact["content_base64"])))
    table = word.tables[0]
    assert len(table.columns) == 3
    assert [table.cell(1, col).text for col in range(3)] == ["vertical", "middle", "right"]


def test_malformed_table_cell_is_rejected_as_value_error():
    import pytest

    document = {
        "schema_version": "1.0",
        "pages": [{"page_number": 1, "blocks": [
            {"type": "table", "table": {"rows": [["not-a-cell-object"]]}}
        ]}],
    }
    with pytest.raises(ValueError, match="Invalid structured document"):
        generate_documents(document, ["docx"])
