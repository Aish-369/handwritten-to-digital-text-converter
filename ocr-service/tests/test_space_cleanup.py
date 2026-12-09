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


def test_prepare_image_rejects_oversized_files(tmp_path, monkeypatch):
    import cleanup
    import pytest

    big = tmp_path / "big.png"
    big.write_bytes(b"x" * 2048)
    monkeypatch.setattr(cleanup, "MAX_FILE_BYTES", 1024)
    with pytest.raises(ValueError, match="larger than"):
        cleanup.prepare_image(str(big))


def test_prepare_image_flattens_transparency_to_rgb(tmp_path):
    from PIL import Image
    import cleanup

    path = tmp_path / "t.png"
    Image.new("RGBA", (10, 10), (0, 0, 0, 0)).save(path)
    out = cleanup.prepare_image(str(path))
    with Image.open(out) as image:
        assert image.mode == "RGB"
        assert image.getpixel((0, 0)) == (255, 255, 255)
