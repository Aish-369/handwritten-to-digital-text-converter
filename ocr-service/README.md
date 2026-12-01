# Internal OCR worker

This service is an internal component called by the PHP API. Do not expose it directly to the public internet.

## Setup

1. Create a Python virtual environment.
2. Install dependencies from `requirements.txt`.
3. Install the Bodhan IndicOCR model dependencies using the model's current official instructions.
4. Set `OCR_WORKER_TOKEN` and `BODHAN_MODEL_PATH` in the process environment.
5. Start with `uvicorn app.main:app --host 127.0.0.1 --port 8001`.

The model adapter uses the IndicOCR interfaces previously exercised in the project's Colab experiment: `IndicDocLayout.backend.detect(image)`, `PageResult`, and `IndicBlockOCR.run(image_path, page)`. Revalidate these interfaces against the exact downloaded model snapshot before a release.

## Internal operations

- `POST /internal/ocr`: authenticated upload processing.
- `POST /internal/export`: reserved for approved document export; currently returns 501 until Unicode-safe generators and font assets are verified.
- `GET /health`: minimal liveness response; does not report model readiness.

## Runtime configuration

See [.env.example](.env.example). Keep the model cache and user documents outside Git. Configure the PHP worker URL to a private, trusted address. Never use an unrestricted public tunnel.

## Known limitations

- OCR requires the Bodhan model snapshot and its compatible dependencies.
- Colab sessions are temporary and are not an always-on hosting service.
- Confidence values are not fabricated; current responses mark all OCR text for human review.
- Export is deliberately not enabled until font embedding and generated files can be verified.
