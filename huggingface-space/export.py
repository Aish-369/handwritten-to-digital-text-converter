"""OCR markdown (with HTML tables) -> blocks and DOCX."""
from bs4 import BeautifulSoup, NavigableString
from markdown_it import MarkdownIt

def to_blocks(markdown):
    """Return list: ('h', level, text) | ('p', text) | ('table', rows)."""
    html = MarkdownIt("commonmark", {"html": True}).enable("table").render(markdown)
    soup = BeautifulSoup(html, "html.parser")
    blocks = []

    def span(cell, attr):
        try:
            return max(1, int(cell.get(attr, 1)))
        except ValueError:
            return 1

    def walk(node):
        for el in node.children:
            if isinstance(el, NavigableString):
                if el.strip():
                    blocks.append(("p", el.strip()))
            elif el.name == "table":
                rows = []
                for tr in el.find_all("tr"):
                    cells = [
                        (c.get_text(" ", strip=True), span(c, "colspan"),
                         span(c, "rowspan"), c.name == "th")
                        for c in tr.find_all(["td", "th"], recursive=False)
                    ]
                    if cells:
                        rows.append(cells)
                if rows:
                    blocks.append(("table", rows))
            elif el.name in ("h1", "h2", "h3", "h4", "h5", "h6"):
                blocks.append(("h", int(el.name[1]), el.get_text(" ", strip=True)))
            elif el.name == "li":
                blocks.append(("p", "• " + el.get_text(" ", strip=True)))
            elif el.name == "p":
                blocks.append(("p", el.get_text().strip()))
            elif el.find(["table", "li", "p"]):
                walk(el)
            elif el.get_text(strip=True):
                blocks.append(("p", el.get_text().strip()))

    walk(soup)
    return blocks


def make_docx(blocks, path):
    from docx import Document
    from docx.oxml.ns import qn

    doc = Document()
    fonts = doc.styles["Normal"].element.get_or_add_rPr().get_or_add_rFonts()
    fonts.set(qn("w:cs"), "Noto Sans Devanagari")

    for block in blocks:
        if block[0] == "h":
            doc.add_heading(block[2], level=min(block[1], 4))
        elif block[0] == "p":
            doc.add_paragraph(block[1])
        else:
            # reserve grid positions for merged cells (colspan / rowspan)
            taken, placed = set(), []
            for r, cells in enumerate(block[1]):
                c = 0
                for text, colspan, rowspan, _ in cells:
                    while (r, c) in taken:
                        c += 1
                    rowspan = min(rowspan, len(block[1]) - r)
                    taken.update((r + i, c + j) for i in range(rowspan)
                                 for j in range(colspan))
                    placed.append((r, c, rowspan, colspan, text))
                    c += colspan
            table = doc.add_table(rows=len(block[1]),
                                  cols=max(c for _, c in taken) + 1)
            table.style = "Table Grid"
            for r, c, rowspan, colspan, text in placed:
                cell = table.cell(r, c)
                if rowspan > 1 or colspan > 1:
                    cell = cell.merge(table.cell(r + rowspan - 1, c + colspan - 1))
                cell.text = text
            doc.add_paragraph()

    doc.save(str(path))
