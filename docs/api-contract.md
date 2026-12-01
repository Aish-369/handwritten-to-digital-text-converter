# Client API contract (planned)

The product will expose exactly two client-facing API operations.

## 1. Submit conversion

**Method:** POST  
**Route:** /api/convert

**Purpose:** Accept a supported handwritten image or PDF and start OCR processing.

The implementation must validate:
- authenticated/authorized request context
- upload presence and size
- allowed file formats using server-side inspection, not filename alone
- page count and resource limits
- safe generated identifiers and private storage paths

The current response includes a conversion identifier, `review_required` status, and page-level Markdown text. OCR output is a draft and must be reviewed by a human.

## 2. Export approved text

**Method:** POST  
**Route:** /api/export

**Purpose:** Generate a DOCX and/or searchable A4 PDF from text explicitly reviewed and approved by the user.

The server must not treat raw OCR output as approved text. It requires `approved: true`, validates `pdf`/`docx` formats and generates A4 outputs. PDF generation requires a configured licensed Devanagari-capable TTF font.

## Internal interfaces

The Python OCR worker and document-generation worker are internal interfaces, not additional client-facing endpoints. They require authentication and must not be exposed as unrestricted public APIs.

## Status

This document records the intended contract. The PHP front controller implements these two public routes. The internal Python worker has separate authenticated endpoints; these are not public client routes. Runtime integration and real model inference still require release verification.
