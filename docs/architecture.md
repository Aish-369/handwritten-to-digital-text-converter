# Architecture

## System flow

1. A client browser on Windows 10/11 submits a handwritten image or PDF to the PHP conversion API over HTTPS.
2. PHP validates the request and forwards it to the authenticated Python worker.
3. The Python worker is hosted temporarily on Hugging Face Spaces and processes pages using Bodhan AI IndicOCR:
   - document layout detection
   - block recognition
   - reading-order reconstruction
4. OCR output is returned with uncertainty information where available.
5. The client presents the result for human review and correction.
6. Only approved text can be sent to the export operation.
7. The document worker creates an editable DOCX and a searchable A4 PDF.
8. The client browser downloads the generated files.

## Hosting boundary

- Hugging Face Spaces hosts only the Python OCR/document worker for the temporary demo.
- The PHP API is a separate public service and must be deployed separately. A developer's Windows laptop or local PHP server is not a shared client endpoint.
- The client-facing editor is a separate frontend scope. It must call only the PHP API, never the internal worker routes.
- The Windows client requires only a supported browser and internet access. It must not install Python, PyTorch, CUDA, PHP, Composer, or Bodhan model files.
- The PHP host stores `API_ACCESS_TOKEN` and `OCR_WORKER_TOKEN` as server secrets. The Space stores the matching `OCR_WORKER_TOKEN` as a Hugging Face Secret. These tokens must be distinct from each other.
- The PHP host calls the Space over HTTPS. The worker must not be exposed as an unauthenticated public endpoint.

## Cross-platform implementation rules

- Use `pathlib.Path` and `tempfile` for Python filesystem operations.
- Use environment variables for model paths, fonts, secrets, and limits. Never hardcode Colab Drive paths or Windows drive letters.
- Select CPU/CUDA at runtime; do not assume a GPU exists.
- Keep uploads, intermediate page images, and generated files in private server-side storage.
- Exchange UTF-8 JSON and binary file content safely. The browser must use file picker/download APIs rather than server filesystem paths.
- Keep client-side code free of server secrets.

## Trust boundaries

- The browser/client is untrusted.
- PHP is the public API boundary and validates every request.
- Python OCR is an internal service; it must authenticate every request.
- Hugging Face Spaces may sleep on free hardware and cold-start; this is a temporary demo host, not an uptime guarantee.
- Uploads, intermediate page images, and generated files are private data.

## Important OCR behavior

OCR is probabilistic. A model output is a draft, not ground truth. The application must preserve the original script and wording, avoid automatic rewriting, and let the user correct uncertain recognition before export.

Do not label OCR confidence as word-level certainty unless the model actually supplies calibrated word-level confidence. Do not fabricate confidence values.

## Release gates

- Pin and verify the complete Bodhan/PyTorch/Transformers runtime on the selected Hugging Face hardware.
- Verify actual model inference, memory use, cold start, and language-wise CER/WER on approved samples.
- Verify Marathi/Hindi shaping in PDF and DOCX in the target Windows readers.
- Verify the live PHP-to-Hugging-Face worker connection.
- Confirm privacy, retention/deletion, model licensing, and hosting costs before production use.

See [Hugging Face + Windows Deployment Guide](huggingface-windows-deployment.md) for setup and acceptance checks.
