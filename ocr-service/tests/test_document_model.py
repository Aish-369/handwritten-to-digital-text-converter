from io import BytesIO
import base64

from docx import Document as WordDocument

from app.document_model import document_to_dict, parse_ocr_text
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
