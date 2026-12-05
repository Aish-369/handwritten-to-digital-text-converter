"""Render each page of a generated PDF to a PNG image."""
from pathlib import Path


def pdf_to_png(pdf_path, out_dir, scale=2.0):
    import pypdfium2 as pdfium

    paths = []
    document = pdfium.PdfDocument(str(pdf_path))
    try:
        for index in range(len(document)):
            target = Path(out_dir) / f"output-page-{index + 1}.png"
            document[index].render(scale=scale).to_pil().save(target)
            paths.append(str(target))
    finally:
        document.close()
    return paths
