# Handwritten to Digital Text Converter

An AI-assisted handwritten-notes conversion system for Marathi, Hindi, English, and mixed Marathi-English handwriting.

## Product goal

Convert handwritten notebook images and PDFs into editable text, then generate searchable A4 PDF and DOCX documents.

The system must preserve the source language and wording. It must not translate, paraphrase, summarize, silently autocorrect, or invent missing words. Uncertain OCR output must be presented for human review before document export.

## Current project status

**What works today:** a Gradio demo on Hugging Face (`huggingface-space/`, mirrored from the live Space `Aishhh369/DocuMind_Deploy`). Flow: upload a handwritten page, convert with IndicOCR, review and edit the text, tick the approval box, choose a style (Handwritten, Colorful, Clean, Original layout) and download PDF, DOCX and/or PNG. Marathi, Hindi and English are supported; tables are rebuilt as real tables.

**What is not verified:** the PHP API + internal worker (`backend/`, `ocr-service/`) pass their automated tests with a mocked OCR engine, but have not been run end to end with real model inference. No accuracy benchmark has been run by this project. The vendor reports about 70% word accuracy for Marathi and 78% for Hindi handwriting, so every result is a draft that a person must review.

**Model licence (important):** the demo uses the gated `bodhan-ai/indic-ocr` model (Indic Open Model License v1.0). Hosting it as a service that other people or companies call needs written approval from Bodhan AI. That approval has been requested and **not yet received**, so the demo is for testing and evaluation only, not for a production client service. See [NOTICE](NOTICE).

**Not for confidential documents:** the demo Space is public. Do not upload private or personal documents.

## Planned architecture (target design, not yet complete)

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

## License and credits

Proprietary, all rights reserved (see [LICENSE](LICENSE)). Built with IndicOCR from Bodhan AI / AI4Bharat. See [NOTICE](NOTICE).
