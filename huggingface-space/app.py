import os
import sys
import tempfile
import traceback
from pathlib import Path

import spaces  # must be imported before torch (ZeroGPU)
import gradio as gr
from huggingface_hub import snapshot_download

from cleanup import clean_text, docx_blocks, prepare_image, safe_block_text
from export import make_docx
from fonts import font_css
from layout_pdf import make_layout_pdf
from notes_style import make_handwritten_pdf, make_notes_pdf
from png_export import pdf_to_png

MODEL_ID = "bodhan-ai/indic-ocr"
MODEL_REVISION = "main"
HANDWRITTEN = "Handwritten style notes"
COLORFUL = "Colorful notes"
CLEAN = "Clean (black & white)"
ORIGINAL = "Original layout (unedited text only)"


def prepare_bodhan_import():
    token = os.environ.get("HF_TOKEN")
    if not token:
        raise RuntimeError(
            "HF_TOKEN secret is missing. Add your Hugging Face token "
            "in Space Settings > Secrets."
        )
    try:
        repo_path = snapshot_download(
            repo_id=MODEL_ID, revision=MODEL_REVISION, token=token
        )
    except Exception as e:
        raise RuntimeError(f"Bodhan model download failed: {e}") from e

    if repo_path not in sys.path:
        sys.path.insert(0, repo_path)
    return repo_path


REPO_PATH = prepare_bodhan_import()
from indic_ocr import IndicOCR  # noqa: E402  (code ships in the model repo)

PARSER = IndicOCR.from_pretrained(REPO_PATH)
# Both model stages are lazy; ZeroGPU works best when they load at startup.
_ = PARSER.layout
_ = PARSER.recognizer
font_css()  # download handwriting fonts once at startup, not per export


@spaces.GPU(duration=120)
def recognize(image_path):
    return PARSER.parse(image_path)


def run_ocr(image_path):
    if not image_path:
        raise gr.Error("Please upload an image first.")

    try:
        image_path = prepare_image(image_path)
    except ValueError as e:  # e.g. file too large: the message is safe to show
        raise gr.Error(str(e)) from e
    except Exception as e:
        traceback.print_exc()
        raise gr.Error("This file could not be read as an image. "
                       "Please upload a JPG or PNG.") from e

    try:
        page = recognize(image_path)
    except Exception as e:
        traceback.print_exc()
        raise gr.Error(f"OCR error: {type(e).__name__}: {e}") from e

    text = clean_text(page["markdown"])
    if not text.strip():
        gr.Warning("No text was found. Please try a clearer, well-lit image.")
    for block in page["blocks"]:
        block["text"] = safe_block_text(block.get("text"))

    state = {"image": image_path, "blocks": page["blocks"], "text": text}
    return text, text, state, False, None


def reset():
    """A new or removed image must not keep the previous page's text or files."""
    return "", "", None, False, None


def export_files(text, style, formats, approved, state):
    if not text or not text.strip():
        raise gr.Error("Please convert an image first.")
    if not approved:
        raise gr.Error("Please review the text and tick the approval box.")
    if not formats:
        raise gr.Error("Please select at least one download format.")
    text = clean_text(text)

    if style == ORIGINAL:
        if not state or text.strip() != state["text"].strip():
            raise gr.Error("Original layout does not include edits. "
                           "Choose another style for edited text.")

        def make_pdf(path):
            make_layout_pdf(state["image"], state["blocks"], path)
    elif style == HANDWRITTEN:
        def make_pdf(path):
            make_handwritten_pdf(text, path)
    else:
        def make_pdf(path):
            make_notes_pdf(text, path, colorful=style == COLORFUL)

    out_dir = Path(tempfile.mkdtemp())
    pdf_path = out_dir / "output.pdf"
    files = []

    def failed(name, error):
        traceback.print_exc()
        gr.Warning(f"Could not create {name}: {type(error).__name__}: {error}")

    if "PDF" in formats or "PNG" in formats:  # PNG pages are rendered from the PDF
        try:
            make_pdf(pdf_path)
            if "PDF" in formats:
                files.append(str(pdf_path))
            if "PNG" in formats:
                files.extend(pdf_to_png(pdf_path, out_dir))
        except Exception as e:
            failed("PDF/PNG", e)

    if "DOCX" in formats:
        try:
            make_docx(docx_blocks(text), out_dir / "output.docx")
            files.append(str(out_dir / "output.docx"))
        except Exception as e:
            failed("DOCX", e)

    pngs = [f for f in files if f.endswith(".png")]
    if "PNG" in formats and not pngs:
        gr.Warning("No PNG pages were created. Please try again or use PDF.")
    return files, pngs


with gr.Blocks(title="DocuMind") as demo:
    gr.Markdown("# DocuMind\nUpload → Convert → Review → Approve → Download")
    state = gr.State()
    image = gr.Image(type="filepath", label="1. Upload image")
    convert = gr.Button("2. Convert", variant="primary")
    editor = gr.Textbox(label="3. Review and edit text (# = title, ## = heading)", lines=18)
    with gr.Accordion("Preview", open=True):
        preview = gr.Markdown(line_breaks=True)
    style = gr.Radio([HANDWRITTEN, COLORFUL, CLEAN, ORIGINAL], value=HANDWRITTEN,
                     label="4. Document style")
    formats = gr.CheckboxGroup(["PDF", "DOCX", "PNG"], value=["PDF", "DOCX", "PNG"],
                               label="5. Download formats")
    approved = gr.Checkbox(label="6. I have reviewed and approve the text")
    export = gr.Button("7. Generate files", variant="primary", interactive=False)
    files = gr.File(label="Download", file_count="multiple")
    pages = gr.Gallery(label="PNG preview", columns=2, height="auto")
    gr.Markdown("*OCR output is an AI draft: always review it before use. "
                "Do not upload confidential documents to this demo. "
                "Built with IndicOCR from Bodhan AI / AI4Bharat.*")

    # the Generate button stays locked until the text has been approved
    approved.change(lambda ok: gr.Button(interactive=bool(ok)), inputs=approved, outputs=export)

    convert.click(run_ocr, inputs=image, outputs=[editor, preview, state, approved, files])
    image.change(reset, outputs=[editor, preview, state, approved, files])
    # any text edit requires approval again
    editor.input(lambda t: (t, False, None), inputs=editor,
                 outputs=[preview, approved, files])
    style.change(lambda: None, outputs=files)
    formats.change(lambda: None, outputs=files)
    export.click(export_files, inputs=[editor, style, formats, approved, state],
                 outputs=[files, pages])
    for event in (convert.click, image.change, editor.input, style.change, formats.change):
        event(lambda: None, outputs=pages)  # clear stale PNG preview

demo.queue(max_size=20).launch()
