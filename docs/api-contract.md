# Client API contract

The product exposes exactly two client-facing API operations. The Python worker routes remain private internal interfaces.

## 1. Submit conversion

**Method:** POST  
**Route:** `/api/convert`

**Purpose:** Accept one JPEG, PNG, or PDF and return ordered OCR page drafts for human review.

The implementation validates authentication, upload presence and size, content signature/MIME, page count, and render resource limits. The response includes a conversion identifier and one entry per source page in original order.

Each page contains:
- `page`: 1-based source page number
- `text`: raw OCR-produced text/Markdown, retained for traceability and compatibility
- `document`: page-level canonical structured document draft, schema version `1.0`
- `review_required: true`

The response also contains a top-level `document` with all page structures combined in original source order. Submit this combined document to `/api/export` after review.

The canonical document model is JSON, not raw HTML. It represents pages, ordered blocks, headings, paragraphs, list items, and tables. A table contains rows and cells; each cell stores text, optional confidence, header status, and row/column spans. Page/block/table bounding boxes are optional and must remain null unless the OCR/layout engine supplies real coordinates. Never fabricate coordinates, confidence, table boundaries, or cell text.

## 2. Export approved document

**Method:** POST  
**Route:** `/api/export`

**Purpose:** Generate native editable DOCX and/or searchable A4 PDF from content explicitly reviewed and approved by the user.

The request must include `approved: true`, one or both formats (`pdf`, `docx`), and either:
- `text`: approved plain text (legacy compatibility), or
- `document`: canonical structured document JSON with `schema_version: "1.0"` and an ordered `pages` array.

For structured documents, supported block types are `paragraph`, `heading`, `list_item`, `table`, and `table_candidate`. A `table_candidate` represents a model-detected table region whose OCR output did not expose explicit cells; it retains the raw text and model-provided geometry/confidence for human structuring and cannot be exported until converted into a real table. Table rows contain cell objects with string `text`, `row_span` and `col_span` from 1 to 32, optional `is_header`, and optional `confidence`. List items may carry `list_type: "bullet" | "ordered"`; omitted values default to bullets for compatibility. Original source-page boundaries are preserved as page breaks in DOCX/PDF exports. Invalid shapes and overlapping merge regions must fail validation rather than silently flattening or dropping content.

The editor must modify this structured document, preserve page/block order, and submit the reviewed version for export. Raw HTML is never rendered or executed. Explicit HTML `table` elements and Markdown tables with a valid separator row may be parsed into table cells; a pipe character in ordinary prose is not sufficient evidence of a table.

### Table export requirements

- DOCX tables must be native editable Word table elements, not screenshots or HTML strings.
- DOCX and PDF exports preserve page boundaries from the structured source document.
- Ordered and bulleted list items remain distinct; PDF repeats/shades a table header only when the first row is explicitly marked as a header.
- PDF tables must be searchable/selectable text with visible cell borders and repeated headers on multipage tables where supported.
- Supported merged cells retain row/column spans.
- Unicode font configuration is required. Correct Marathi/Hindi shaping still requires visual verification in the target PDF reader; a registered font alone is not proof of correct shaping.
- Uncertain or malformed structures must remain reviewable and must not be silently converted into guessed rows/cells.

## Internal interfaces

The Python OCR worker and document-generation worker are internal interfaces, not additional client-facing endpoints. They require authentication and must not be exposed as unrestricted public APIs.

## Verification status

The API contract describes the intended data flow. Parser/exporter regression tests are being added. Real handwritten table-boundary detection, cell-level editing in the client UI, PHP-to-worker integration, actual Bodhan inference, and visual Marathi/Hindi PDF shaping remain release gates. Do not claim the feature is production-ready until those are verified.
