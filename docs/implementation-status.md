# Implementation status

Last updated: 2026-12-03

## Repository and delivery

- [x] Initial project documentation committed.
- [x] Isolated implementation branch created: `implementation/phase-1-foundation`.
- [x] PHP front controller committed with exactly two client routes.
- [x] Internal Python worker scaffold committed.
- [x] GitHub Actions CI workflow added.
- [x] Core implementation merged to main; continue release-gate verification.

## PHP API

- [x] Bearer token gate.
- [x] Upload presence, size, and MIME validation.
- [x] Internal worker bearer token.
- [x] Export approval and format validation.
- [x] PHP syntax check in GitHub Actions CI.
- [ ] PHP-to-worker integration tests in a deployed-like environment.
- [x] Require HTTPS for remote worker URLs; allow HTTP only for loopback and bound worker timeout.
- [ ] Private durable upload/job storage and lifecycle cleanup remain required before production.

## Python worker

- [x] Internal OCR endpoint and bearer authentication.
- [x] Image and PDF input validation/page conversion.
- [x] Lazy Bodhan IndicOCR adapter using the previously tested interfaces.
- [x] Basic security tests, including bearer parsing, MIME/signature mismatch rejection, and single-inference serialization.
- [ ] Install and test exact model dependencies in a clean Colab runtime.
- [x] Add reproducible benchmark protocol in `docs/indicocr-benchmark-protocol.md`.
- [ ] Execute OCR on verified Marathi, Hindi, English, and mixed samples.
- [x] Serialize GPU OCR inference by default and bound aggregate PDF render pixels.
- [x] Validate PDF signature and JPEG/PNG decoder format against declared MIME type.
- [ ] Add deployment-level request/job deadlines, queueing, and load tests.

## Export

- [x] DOCX generation code for approved text (font rendering still needs Office verification).
- [x] Preserve approved paragraph edge whitespace through block parsing.
- [x] Searchable PDF generation code with embedded configured Unicode TTF (font asset/runtime still pending).
- [x] Artifact response design uses the existing export route and Base64 payloads.
- [x] Exporter parses pipe-delimited Markdown tables into real editable DOCX tables and bordered PDF tables; paragraphs around tables are preserved.
- [ ] Verify table export visually with real Bodhan Markdown from a live OCR runtime.
- [ ] Test actual output files in office/PDF readers.

## Important truth-in-status

DOCX/PDF generator code is now present. PDF export deliberately returns a configuration error until a licensed Devanagari-capable TTF is supplied via PDF_FONT_PATH. DOCX names a configurable font but does not embed a font file. GitHub Actions passed for main commit `e5f2a8838c6cdb9f3bcf77e69a60a265723714b6` after the upload/export hardening merge. The merged changes include upload signature/MIME checks, case-insensitive bearer auth, serialized inference, and approved paragraph whitespace regression coverage. This does not prove actual PHP-to-worker integration or Bodhan model inference. No actual Bodhan model inference, multilingual accuracy benchmark, PDF Indic shaping verification, or PHP-to-worker end-to-end test has been verified. The repository still does not contain a verified end-to-end OCR demo. CI results must be checked after GitHub runs it. No production deployment has been performed.

## Client demo release gate

A client-facing demo is **not yet verified**. Do not present this branch as a working end-to-end product until all checks below pass in one connected environment:

- [ ] Confirm the exact Bodhan snapshot and its dependency/runtime compatibility.
- [ ] Run real OCR through the internal worker using a client-approved sample; retain the raw output.
- [ ] Call the PHP `POST /api/convert` route and verify it returns that real worker output.
- [ ] Edit/review the returned text and explicitly approve it; verify unapproved export is rejected.
- [ ] Generate DOCX and PDF through PHP `POST /api/export`; verify actual downloaded files open and preserve Marathi/Hindi shaping, paragraphs, and reading order.
- [ ] Verify the PHP response's Base64 artifact handling in the intended client integration. The current API returns Base64 JSON; it does not itself provide download URLs.
- [ ] Run integration tests with the PHP API and worker connected; record exact commands, environment versions, and results.

Do not use Colab as a permanent public worker. A Colab runtime is temporary and must not be exposed through an unrestricted tunnel. A demo using Colab is acceptable only as a controlled, temporary technical demonstration with private access and explicit client understanding of its limitations.

## Recent merged hardening (2026-12-03)\n\n- PR #7: serialize OCR inference and security tests.\n- PR #10: bound PHP worker response memory.\n- PR #12: deployment security checklist.\n- PR #14: upload signature/MIME validation and approved-text whitespace regression tests.\n- PRs #8, #9, #11, and #13 remain historical open PRs; PR #9/#11 changes were integrated through PR #14.\n\n## Audit notes

- The current worker health route is liveness-only; it does not prove model readiness.
- The current automated tests validate worker behavior and DOCX text extraction, but do not run Bodhan inference or the PHP-to-worker path.
- PDF generation code embeds a configured TTF, but ReportLab TTF embedding alone does not establish correct Indic shaping. Verify with actual Marathi/Hindi sample PDFs in target readers before claiming support.
- The current implementation is backend-only. No client frontend is included in this scope.


## Structured document and table work in progress (2026-12-03)

- [x] Add schema-versioned canonical document dataclasses for pages, ordered blocks, tables, and cells.
- [x] Parse explicit HTML table structures and Markdown tables with a valid separator row.
- [x] Consume Bodhan's per-block layout JSON: use the model's `Table` label, reading order, bounding box, and confidence instead of relying only on flattened page Markdown.
- [x] Retain detected table regions without explicit cell structure as `table_candidate`; export rejects unresolved candidates rather than inventing rows or columns.
- [x] Do not infer a table from a pipe character in ordinary paragraph text.
- [x] Preserve HTML table header and rowspan/colspan metadata when explicitly present.
- [x] Return canonical structured page data alongside raw OCR text from the internal worker.
- [x] Accept canonical structured JSON through the existing export operation; no third client-facing route added.
- [x] Generate native editable DOCX tables from structured table blocks.
- [x] Generate bordered, searchable PDF table text and preserve supported spans (visual Indic shaping remains unverified).
- [x] Add parser/API/DOCX regression coverage; CI passed 52 Python tests and PHP syntax validation on commit `acea6b9e36d9b489f26d2aefbd79f02934a0682b` (2 upstream deprecation warnings remain). The latest rowspan-grid regression additions are running in CI separately.
- [ ] Validate Bodhan's table region detection and per-cell recognition on genuine client handwriting. The adapter now consumes model-provided Table layout blocks and HTML/Markdown cell structure, but accuracy and completeness on the client's samples remain unmeasured.
- [ ] Table cell editing UI is outside this backend/AI repository scope; the API now has a structured representation the client can edit and submit.
- [ ] Add real-image table benchmark samples and independently verified cell-level ground truth.
- [x] Add pinned Colab benchmark notebook for Bodhan snapshot `cd50d301d0e17e8ecb32fc49c8ccbd7914dcfc25`, with private dataset manifest, raw output retention, and per-language sample counts.
- [x] Add standalone CER/WER scoring helper and tests; empty/failed outputs remain counted.
- [ ] Execute the Colab notebook on a free GPU and report actual per-language baseline results; no baseline has been fabricated or run in this session.
- [ ] Verify PDF merged-cell layout, multipage repeat headers, and Marathi/Hindi glyph shaping in target readers.
- [x] Add PHP-to-worker integration tests using a local deterministic mock worker (upload forwarding, JSON export forwarding, and approval rejection).

**Do not overstate this milestone:** The structured representation and exporter paths are implemented and CI-tested. That does not prove the OCR model can visually detect handwritten tables. It also does not prove real Bodhan OCR accuracy, PHP-worker integration, or production readiness.


## Additional table-export hardening (2026-12-03)

- [x] Correct PDF merged-cell grid placement so colspan cells occupy their real columns.
- [x] Calculate table width when prior-row rowspan cells occupy columns in later rows.
- [x] Reject row/column spans that exceed table bounds.
- [x] Add PDF grid and DOCX rowspan regression tests.
- [ ] Re-run CI on the latest branch head and confirm all tests pass.


## Client handover structure and formatting additions (2026-12-04)

- [x] Add a client handover guide with the two public API operations, examples, structured document rules, setup, privacy boundaries, and acceptance checklist.
- [x] Preserve original source-page boundaries as explicit page breaks in DOCX and PDF generation.
- [x] Preserve ordered versus bulleted list metadata in the canonical document model and DOCX/PDF export.
- [x] Repeat/shade PDF table headers only when the first row is explicitly marked as a header.
- [x] Add regression tests for DOCX page breaks and ordered/bulleted list styles.
- [x] Run CI on the current branch head and inspect all test results.
- [ ] Verify generated Marathi/Hindi PDF and DOCX visually in target readers.
- [ ] Verify live PHP-to-worker integration against the actual Python worker and real Bodhan inference with approved handwriting samples.
- [ ] Confirm model and font licensing, private storage/retention, and production deployment controls.

These formatting changes improve structure preservation in generated documents, but they do not certify visual Indic shaping or real OCR accuracy.


## Latest CI result (2026-12-04)

- [x] Pin worker dependencies to the versions resolved and tested by the CI environment.
- [x] Fix PHP export forwarding to send `application/json` to the Python `ExportRequest`; multipart remains reserved for file uploads.
- [x] Add real PHP built-in-server + mock-worker integration coverage to CI.
- [x] Use the current PyMuPDF module import in the worker and regression tests.
- [x] Earlier branch-head CI run 47261985290: **55 Python tests passed, 1 warning**; PHP syntax check passed.
- [x] Integration test initially exposed PHP sending export data as multipart while the worker expects JSON; fixed in commit `46b9de332315d9f8a8abdf158a01493c665beea6`.
- [x] Latest CI run 47264414045: **58 Python tests passed, 1 warning**; PHP syntax check passed.
- [ ] The remaining pytest warning is Starlette TestClient/httpx deprecation; GitHub Actions also emits Node 20 deprecation notices for existing setup actions.
- [ ] CI integration uses a deterministic mock worker. It verifies PHP HTTP/upload/JSON forwarding, not live Python-worker deployment or Bodhan inference.
