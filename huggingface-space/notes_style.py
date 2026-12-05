"""Approved text -> Handwritten / Colorful / Clean notes PDF. Shabd badalle jat nahit."""
import html
import re

from export import to_blocks

PALETTE = [("#1d4ed8", "#eff6ff"), ("#15803d", "#f0fdf4"), ("#c2410c", "#fff7ed"),
           ("#7e22ce", "#faf5ff"), ("#be185d", "#fdf2f8"), ("#0f766e", "#f0fdfa")]
NUMBERED = re.compile(r"^\d{1,2}\.\s+\S")
HAND_COLORS = ["#7e22ce", "#1d4ed8", "#15803d", "#c2410c", "#be185d"]
INK = "#1b2a4a"
FONTS = ("https://fonts.googleapis.com/css2?family=Caveat:wght@700"
         "&family=Kalam:wght@400;700&family=Patrick+Hand&display=swap")


def parse_notes(text):
    """Return ('h', level, text) | ('p', text) | ('table', rows). Oli jashya aahet tashya."""
    blocks = []
    chunks = re.split(r"(?is)(<table\b.*?</table>)", text or "")
    for chunk in chunks:
        if chunk.lower().startswith("<table"):
            blocks.extend(b for b in to_blocks(chunk) if b[0] == "table")
            continue
        lines = chunk.split("\n")
        i = 0
        while i < len(lines):
            line = lines[i].rstrip()
            nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
            heading = re.match(r"^(#{1,6})\s+(.*)$", line)
            if line.startswith("|") and re.match(r"^\|[\s:|-]+\|$", nxt):
                end = i
                while end < len(lines) and lines[end].strip().startswith("|"):
                    end += 1
                table = "\n".join(l.strip() for l in lines[i:end])
                blocks.extend(b for b in to_blocks(table) if b[0] == "table")
                i = end
                continue
            if heading:
                blocks.append(("h", len(heading.group(1)), heading.group(2)))
            elif (NUMBERED.match(line) and len(line) <= 50
                  and (i == 0 or not lines[i - 1].strip()) and not NUMBERED.match(nxt)):
                blocks.append(("h", 2, line))  # "1. Basic Data Types" sarkhe subheading
            elif line.strip():
                blocks.append(("p", line))
            i += 1
    return blocks


def inline(text):
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(text, quote=False))


def table_html(rows):
    out = []
    for cells in rows:
        tds = "".join(
            f'<{"th" if head else "td"} colspan="{cs}" rowspan="{rs}">{inline(t)}'
            f'</{"th" if head else "td"}>' for t, cs, rs, head in cells)
        out.append(f"<tr>{tds}</tr>")
    return f"<table>{''.join(out)}</table>"


def split_title(blocks):
    if blocks and blocks[0][0] == "h" and not NUMBERED.match(blocks[0][2]):
        return blocks[0][2], blocks[1:]
    return "", blocks


def build_notes_html(text, colorful=True):
    title, blocks = split_title(parse_notes(text))

    sections = [[None, []]]  # [heading, body]
    for block in blocks:
        if block[0] == "h":
            sections.append([block[2], []])
        elif block[0] == "p":
            sections[-1][1].append(f"<p>{inline(block[1])}</p>")
        else:
            sections[-1][1].append(table_html(block[1]))

    cards = []
    for heading, body in sections:
        if heading is None and not body:
            continue
        dark, light = PALETTE[len(cards) % len(PALETTE)] if colorful else ("#1f2937", "#ffffff")
        head = f'<h2 style="color:{dark}">{inline(heading)}</h2>' if heading else ""
        cards.append(f'<div class="card" style="border-color:{dark};background:{light}">'
                     f'{head}{"".join(body)}</div>')

    top = f"<h1>{inline(title)}</h1>" if title else ""
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
@page {{ size: A4; margin: 14mm; }}
body {{ margin: 0; color: #1e293b; font-size: 11.5pt; line-height: 1.55;
       font-family: 'Noto Sans', 'Noto Sans Devanagari', sans-serif; }}
h1 {{ text-align: center; font-size: 22pt; margin: 0 0 14px; padding-bottom: 6px;
     border-bottom: 3px solid {"#f59e0b" if colorful else "#1f2937"}; }}
h2 {{ font-size: 14pt; margin: 0 0 6px; break-after: avoid; }}
.card {{ border: 1.5px solid; border-left-width: 6px; border-radius: 8px;
        padding: 10px 14px; margin: 0 0 12px; }}
p {{ margin: 0 0 3px; white-space: pre-wrap; overflow-wrap: anywhere; }}
table {{ width: 100%; border-collapse: collapse; background: #fff; margin: 6px 0; }}
td, th {{ border: 1px solid #64748b; padding: 4px 8px; text-align: left; vertical-align: top; }}
th {{ background: #e2e8f0; }}
</style></head><body>{top}{''.join(cards)}</body></html>"""


def hand_table(rows):
    out = []
    for r, cells in enumerate(rows):
        tag = "th" if r == 0 else "td"  # pahili oli = header
        out.append("<tr>" + "".join(
            f'<{tag} colspan="{cs}" rowspan="{rs}">{inline(t)}</{tag}>'
            for t, cs, rs, _ in cells) + "</tr>")
    return f'<table class="grid">{"".join(out)}</table>'


def build_handwritten_html(text):
    """Pandhra kagad, hataane lihilya sarkhe font, rangit chaukon ani tables."""
    title, blocks = split_title(parse_notes(text))

    items, current = [], None  # ["box", heading, lines] | ["table", rows]
    for block in blocks:
        if block[0] == "table":
            items.append(["table", block[1]])
            current = None
        elif block[0] == "h":
            current = ["box", block[2], []]
            items.append(current)
        else:
            if current is None:
                current = ["box", None, []]
                items.append(current)
            current[2].append(block[1])

    color_index = 0

    def next_color():
        nonlocal color_index
        color = HAND_COLORS[color_index % len(HAND_COLORS)]
        color_index += 1
        return color

    def box(item):
        color = next_color()
        head = f'<h2 style="color:{color}">{inline(item[1])}</h2>' if item[1] else ""
        body = "".join(f"<p>{inline(line)}</p>" for line in item[2])
        return f'<div class="box" style="border-color:{color}">{head}{body}</div>'

    def short(item):
        return item[0] == "box" and item[1] and item[2] and sum(map(len, item[2])) <= 110

    parts, i = [], 0
    while i < len(items):
        item = items[i]
        if item[0] == "table":
            parts.append(hand_table(item[1]))
        elif short(item) and i + 1 < len(items) and short(items[i + 1]):
            # don chhote mudde shejari shejari
            parts.append(f'<div class="pair"><div>{box(item)}</div>'
                         f'<div>{box(items[i + 1])}</div></div>')
            i += 1
        elif item[1] and not item[2]:
            parts.append(f'<h2 style="color:{next_color()}">{inline(item[1])}</h2>')
        else:
            parts.append(box(item))
        i += 1

    top = f'<h1>{inline(title)}</h1><div class="rule"></div>' if title else ""
    return f"""<!doctype html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="{FONTS}"><style>
@page {{ size: A4; margin: 13mm 14mm; }}
body {{ margin: 0; color: {INK}; font-size: 13.5pt; line-height: 1.4;
       font-family: 'Patrick Hand', 'Kalam', 'Noto Sans', 'Noto Sans Devanagari', sans-serif; }}
h1, h2, .grid th {{ font-family: 'Caveat', 'Kalam', 'Noto Sans Devanagari', cursive; }}
h1 {{ text-align: center; font-size: 34pt; line-height: 1.15; margin: 0; }}
.rule {{ width: 40mm; margin: 4px auto 18px; border-top: 2.5px solid {INK}; }}
h2 {{ font-size: 21pt; line-height: 1.2; margin: 0 0 4px; break-after: avoid; }}
.box {{ border: 1.8px solid; padding: 9px 17px 11px; margin: 0 0 15px; }}
.pair {{ display: flex; gap: 14px; break-inside: avoid; }}
.pair > div {{ flex: 1 1 0; min-width: 0; display: flex; flex-direction: column; }}
.pair .box {{ flex: 1; }}
p {{ margin: 0 0 2px; white-space: pre-wrap; overflow-wrap: anywhere; }}
.grid {{ width: 100%; border-collapse: collapse; border: 1.8px solid {INK}; margin: 0 0 15px; }}
.grid td, .grid th {{ border: 1px solid #8a93a8; padding: 8px 13px; text-align: left;
                     vertical-align: middle; }}
.grid th {{ font-size: 19pt; color: {HAND_COLORS[0]}; border-bottom: 1.8px solid {INK}; }}
.grid td:first-child {{ font-weight: bold; }}
tr {{ break-inside: avoid; }}
</style></head><body>{top}{''.join(parts)}</body></html>"""


def make_handwritten_pdf(text, path):
    from weasyprint import HTML
    from weasyprint.text.fonts import FontConfiguration

    HTML(string=build_handwritten_html(text)).write_pdf(
        str(path), font_config=FontConfiguration())


def make_notes_pdf(text, path, colorful=True):
    from weasyprint import HTML

    HTML(string=build_notes_html(text, colorful)).write_pdf(str(path))
