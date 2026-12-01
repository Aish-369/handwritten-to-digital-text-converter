# Architecture

## System flow

1. A client submits a handwritten image or PDF to the PHP conversion API.
2. PHP validates the request and stores the upload in private storage.
3. The internal Python OCR worker processes pages using Bodhan AI IndicOCR:
   - document layout detection
   - block recognition
   - reading-order reconstruction
4. OCR output is returned with uncertainty information where available.
5. The client presents the result for human review and correction.
6. Only approved text can be sent to the export operation.
7. The document worker creates an editable DOCX and a searchable A4 PDF.

## Trust boundaries

- The browser/client is untrusted.
- PHP is the public API boundary and validates every request.
- Python OCR is an internal service; it must not be directly exposed without authentication.
- Colab is a temporary demo runtime. Its URL may change and the runtime may stop.
- Uploads, intermediate page images, and generated files are private data.

## Important OCR behavior

OCR is probabilistic. A model output is a draft, not ground truth. The application must preserve the original script and wording, avoid automatic rewriting, and let the user correct uncertain recognition before export.

Do not label OCR confidence as word-level certainty unless the model actually supplies calibrated word-level confidence. Do not fabricate confidence values.

## Hosting boundary

The first demo may use Colab GPU for inference. This does not provide reliable always-on hosting, durable storage, or production availability. Production deployment will require a separately selected compute environment and explicit cost review.
