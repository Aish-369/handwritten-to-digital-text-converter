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

The response contract will include a conversion identifier and processing status. Exact response fields will be finalized with the first working PHP/Python integration.

## 2. Export approved text

**Method:** POST  
**Route:** /api/export

**Purpose:** Generate a DOCX and/or searchable A4 PDF from text explicitly reviewed and approved by the user.

The server must not treat raw OCR output as approved text. It must validate the requested output formats and safely generate documents.

## Internal interfaces

The Python OCR worker and document-generation worker are internal interfaces, not additional client-facing endpoints. They require authentication and must not be exposed as unrestricted public APIs.

## Status

This document records the intended contract. Routes are not implemented yet; do not treat this design document as evidence of a working API.
