import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[2] / "huggingface-space"))  # append: huggingface-space/app.py must not shadow the ocr-service app package

from cleanup import clean_text, docx_blocks, safe_block_text  # noqa: E402


def test_clean_text_replaces_word_marker_and_control_chars():
    assert clean_text("नमस्कार▁जग\x00 x") == "नमस्कार जग x"
    assert clean_text(None) == ""


def test_safe_block_text_rebuilds_tables_and_drops_other_markup():
    out = safe_block_text("<table><tr><td onclick='x()'>a</td></tr></table><script>1</script>")
    assert "onclick" not in out
    assert "<script>" not in out
    assert "<table" in out


def test_docx_blocks_strip_bold_markers():
    assert docx_blocks("**bold** x") == [("p", "bold x")]
