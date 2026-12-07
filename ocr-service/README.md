# Internal OCR worker

This service is an internal component called by the PHP API. Do not expose it directly to the public internet.

## Setup

1. Create a Python virtual environment.
2. Install dependencies from `requirements.txt` (use `requirements-dev.txt` to also get test tools).
3. Install the Bodhan IndicOCR model dependencies using the model's current official instructions.
4. Set `OCR_WORKER_TOKEN` and `BODHAN_MODEL_PATH` in the process environment.
5. Start with `uvicorn app.main:app --host 127.0.0.1 --port 8001`.

Export accepts human-approved text plus tables, either pipe-delimited Markdown or the HTML `<table>` markup IndicOCR returns by default (parsed by a restricted table parser in `app/document_model.py`; no other HTML is accepted). Tables are emitted as real editable DOCX tables and bordered PDF tables; surrounding paragraphs are preserved. The model adapter uses the snapshot's public interfaces verified in the project's Colab runtime: `IndicDocLayout.detect(image_path)` returns a `PageResult`, which is passed to `IndicBlockOCR.run(image_path, layout)`. The adapter preserves the returned Markdown and does not rewrite OCR text. A mocked regression test covers this call sequence; real model inference must still be verified on the target GPU/runtime.

## Internal operations

- `POST /internal/ocr`: authenticated upload processing.
- `POST /internal/export`: generates DOCX and/or PDF from explicitly approved text. PDF requires a licensed Devanagari-capable TrueType font configured through `PDF_FONT_PATH`; the generated artifact bytes are returned as Base64 in the JSON response.
- `GET /health`: minimal liveness response; does not report model readiness.

## Runtime configuration

See [.env.example](.env.example). Keep the model cache and user documents outside Git. Configure the PHP worker URL to a private, trusted address. Never use an unrestricted public tunnel.

## Known limitations

- OCR requires the Bodhan model snapshot and its compatible dependencies.
- Colab sessions are temporary and are not an always-on hosting service.
- Confidence values are not fabricated; current responses mark all OCR text for human review.
- DOCX and PDF generation code is present, but final Marathi/Hindi rendering must be verified with the chosen office/PDF readers. PDF export refuses to run without the configured Unicode font.
