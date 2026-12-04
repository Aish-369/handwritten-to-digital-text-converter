# Handwritten to Digital Text Converter

An AI-assisted handwritten-notes conversion system for Marathi, Hindi, English, and mixed Marathi-English handwriting.

## Product goal

Convert handwritten notebook images and PDFs into editable text, then generate searchable A4 PDF and DOCX documents.

The system must preserve the source language and wording. It must not translate, paraphrase, summarize, silently autocorrect, or invent missing words. Uncertain OCR output must be presented for human review before document export.

## Current project status

The repository contains a backend foundation: a plain-PHP API front controller, an authenticated internal Python worker, a Bodhan IndicOCR adapter, and PDF/DOCX generation code. The API and worker are not yet verified as a connected end-to-end client demo. Real OCR tests show that output needs human correction, especially for Marathi.

The temporary deployment target is Hugging Face Spaces for the Python OCR worker. The client must be able to use the application from Windows 10/11 through a browser; Windows users should not need to install Python, CUDA, PyTorch, or model weights. The PHP API remains a separate public service and must be hosted separately from the Hugging Face worker.

## Planned architecture

- **PHP API:** plain/core PHP; no Laravel; the only public client API boundary.
- **Python OCR worker:** Bodhan AI IndicOCR for layout detection and text recognition, hosted temporarily on Hugging Face Spaces.
- **Human review:** user checks and edits OCR output before approval.
- **Document generation:** create editable DOCX and searchable A4 PDF from approved text.
- **Windows client:** browser-based upload, review, and download; no local AI runtime.
- **Storage:** private upload/output storage; never commit user notes or generated documents.

Only two client-facing API operations are planned:
1. Submit a document for conversion.
2. Export user-approved text as PDF/DOCX.

Internal OCR and document-worker interfaces are not public client APIs.

## Supported input and languages

- Handwritten page images and PDFs
- Marathi, Hindi, English, and mixed Marathi-English
- Preserve reading order, paragraphs, headings, and lists where detected
- Flag uncertain text for human correction

## Safety and privacy principles

- Do not commit model weights, access tokens, credentials, private notes, or generated user documents.
- Keep uploads outside the public web root.
- Validate file type, file size, and request data on the server.
- Keep worker credentials server-side; never expose them to browser JavaScript.
- Do not export until the user has reviewed and approved the recognized text.

## Development and deployment

See [Architecture](docs/architecture.md), [API contract](docs/api-contract.md), the [Client Handover Guide](docs/client-handover-guide.md), and the [Hugging Face + Windows Deployment Guide](docs/huggingface-windows-deployment.md).

The Hugging Face deployment guide documents the temporary hosting boundary, Windows compatibility requirements, secrets, model-runtime release gates, and client acceptance checks. It does not claim that live model inference or production deployment has already been verified.

## License

Private project. No open-source license has been selected.
