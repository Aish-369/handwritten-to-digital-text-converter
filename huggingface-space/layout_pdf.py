"""Original-style page: keeps lines, boxes, colours and text positions."""
import html
import math
import re

import numpy as np
from PIL import Image


def hex_color(pixels, default="#000000"):
    if len(pixels) == 0:
        return default
    # kadecha fikat (anti-alias) pixels sodun gadad rang ghya
    brightness = pixels.astype(int).sum(axis=1)
    core = pixels[brightness <= np.percentile(brightness, 35)]
    r, g, b = np.median(core, axis=0).astype(int)
    return f"#{r:02x}{g:02x}{b:02x}"


def ink_mask(rgb):
    background = np.median(rgb.reshape(-1, 3), axis=0)
    return np.abs(rgb.astype(int) - background).sum(axis=2) > 90


def find_lines(rgb, mask, horizontal=True):
    """Lamb saral reshaa shodha. Return (x, y, w, h, color)."""
    m = mask if horizontal else mask.T
    min_len = int(m.shape[1] * (0.12 if horizontal else 0.07))
    groups = []  # [start, end, first_row, last_row]
    for y in range(m.shape[0]):
        edges = np.flatnonzero(np.diff(np.concatenate(([0], m[y].view(np.int8), [0]))))
        for s, e in zip(edges[::2], edges[1::2]):
            if e - s < min_len:
                continue
            for g in groups:
                if y - g[3] <= 1 and s <= g[1] and e >= g[0]:
                    g[0], g[1], g[3] = min(g[0], s), max(g[1], e), y
                    break
            else:
                groups.append([s, e, y, y])

    lines = []
    for s, e, top, bottom in groups:
        thick = bottom - top + 1
        if thick > 12:  # jaad bhag (photo / bharlela box) reshaa nahi
            continue
        if horizontal:
            region, sel = rgb[top:bottom + 1, s:e], mask[top:bottom + 1, s:e]
            box = (s, top, e - s, thick)
        else:
            region, sel = rgb[s:e, top:bottom + 1], mask[s:e, top:bottom + 1]
            box = (top, s, thick, e - s)
        lines.append((*map(int, box), hex_color(region[sel])))
    return lines


def fit_size(text, w, h):
    """Text block chya box madhe basel asa font size."""
    rows = text.split("\n")
    size = min(h / 1.2, 90.0)
    while size > 6:
        used = sum(max(1, math.ceil(len(r) * size * 0.5 / max(w, 1))) for r in rows)
        if used * size * 1.2 <= h * 1.05:
            break
        size -= 0.5
    return size


def clean(text):
    text = re.sub(r"(?m)^#{1,6}\s*", "", text)
    text = html.escape(text, quote=False)
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)


def build_html(image_path, blocks):
    image = Image.open(image_path).convert("RGB")
    width, height = image.size
    rgb = np.asarray(image)
    mask = ink_mask(rgb)
    parts, tables = [], []

    for block in blocks:
        text = (block.get("text") or "").strip()
        if not text:
            continue
        x0, y0, x1, y1 = (int(v) for v in block["bbox_xyxy"])
        w, h = max(x1 - x0, 1), max(y1 - y0, 1)
        color = hex_color(rgb[y0:y1, x0:x1][mask[y0:y1, x0:x1]])
        pos = f"left:{x0}px;top:{y0}px;width:{int(w * 1.04) + 4}px;color:{color}"

        if "<table" in text:
            tables.append((x0, y0, x1, y1))
            rows = max(text.count("<tr"), 1)
            size = max(7, min(h / rows * 0.5, 26))
            parts.append(f'<div class="b" style="{pos};font-size:{size:.1f}px">{text}</div>')
        else:
            size = fit_size(text, w, h)
            parts.append(f'<div class="b t" style="{pos};font-size:{size:.1f}px">'
                         f'{clean(text)}</div>')

    for x, y, w, h, color in find_lines(rgb, mask, True) + find_lines(rgb, mask, False):
        cx, cy = x + w / 2, y + h / 2
        # table chya aatlya reshaa HTML table swatah kadhto
        if any(a - 8 <= cx <= c + 8 and b - 8 <= cy <= d + 8 for a, b, c, d in tables):
            continue
        parts.append(f'<div class="b" style="left:{x}px;top:{y}px;width:{w}px;'
                     f'height:{h}px;background:{color}"></div>')

    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
@page {{ size: {width}px {height}px; margin: 0; }}
html, body {{ margin: 0; padding: 0; }}
body {{ width: {width}px; height: {height}px; position: relative;
       font-family: 'Noto Sans', 'Noto Sans Devanagari', sans-serif; }}
.b {{ position: absolute; line-height: 1.2; }}
.t {{ white-space: pre-wrap; }}
table {{ border-collapse: collapse; width: 100%; }}
td, th {{ border: 1px solid #222; padding: 2px 5px; vertical-align: top; }}
</style></head><body>{''.join(parts)}</body></html>"""


def make_layout_pdf(image_path, blocks, path):
    from weasyprint import HTML

    HTML(string=build_html(image_path, blocks)).write_pdf(str(path))
