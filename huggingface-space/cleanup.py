"""Input and output safety helpers used by app.py."""
import html
import os
import re
import tempfile
from pathlib import Path

from PIL import Image, ImageOps

from notes_style import parse_notes, table_html

MAX_SIDE = 3000
MAX_FILE_BYTES = 25 * 2**20  # reject huge uploads before decoding
# characters that are not allowed inside DOCX (XML) files
CONTROL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff￾￿]")


def clean_text(text):
    """Convert tokenizer space markers (U+2581) and drop invalid control characters."""
    return CONTROL.sub("", (text or "").replace("▁", " "))


def prepare_image(path):
    """Apply camera rotation, flatten to RGB and limit very large photos."""
    if os.path.getsize(path) > MAX_FILE_BYTES:
        raise ValueError(f"The image is larger than {MAX_FILE_BYTES // 2**20} MB. Please upload a smaller photo.")
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source)
        if image.mode in ("RGBA", "LA", "P"):
            image = image.convert("RGBA")
            white = Image.new("RGBA", image.size, "white")
            image = Image.alpha_composite(white, image)
        image = image.convert("RGB")
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    target = Path(tempfile.mkdtemp()) / "page.png"
    image.save(target)
    return str(target)


def safe_block_text(text):
    """Rebuild model-produced table HTML so no other markup reaches the PDF engine."""
    text = clean_text(text)
    if "<table" not in text.lower():
        return text
    parts = []
    for block in parse_notes(text):
        if block[0] == "table":
            parts.append(table_html(block[1]))
        else:
            parts.append(f"<div>{html.escape(block[-1])}</div>")
    return "".join(parts)


def docx_blocks(text):
    """Blocks for DOCX export, without literal ** markers."""
    def plain(value):
        return re.sub(r"\*\*(.+?)\*\*", r"\1", value)

    blocks = []
    for block in parse_notes(clean_text(text)):
        if block[0] == "h":
            blocks.append(("h", block[1], plain(block[2])))
        elif block[0] == "p":
            blocks.append(("p", plain(block[1])))
        else:
            rows = [[(plain(c[0]), *c[1:]) for c in row] for row in block[1]]
            blocks.append(("table", rows))
    return blocks
