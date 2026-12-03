# Implementation status

Last updated: 2026-12-03

## Repository and delivery

- [x] Initial project documentation committed.
- [x] Isolated implementation branch created: `implementation/phase-1-foundation`.
- [x] PHP front controller committed with exactly two client routes.
- [x] Internal Python worker scaffold committed.
- [x] GitHub Actions CI workflow added.
- [x] Merge implementation branch after CI and code review pass (see current main history).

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
- [x] Basic security tests.
- [ ] Install and test exact model dependencies in a clean Colab runtime.
- [x] Add reproducible benchmark protocol in `docs/indicocr-benchmark-protocol.md`.
- [ ] Execute OCR on verified Marathi, Hindi, English, and mixed samples.
- [x] Serialize OCR inference to one request at a time until hardware-specific load testing is completed; bound aggregate PDF render pixels.
- [x] Add regression tests for invalid bearer tokens, malformed authorization schemes, and unsupported export formats (PR #7 CI passed; PR remains draft and is not merged).
- [ ] Add deployment-level request/job deadlines, queueing, and load tests.

## Export

- [x] DOCX generation code for approved text (font rendering still needs Office verification).
- [x] Searchable PDF generation code with embedded configured Unicode TTF (font asset/runtime still pending).
- [x] Artifact response design uses the existing export route and Base64 payloads.
- [x] Exporter parses pipe-delimited Markdown tables into real editable DOCX tables and bordered PDF tables; paragraphs around tables are preserved.
- [ ] Verify table export visually with real Bodhan Markdown from a live OCR runtime.
- [ ] Test actual output files in office/PDF readers.

## Important truth-in-status

DOCX/PDF generator code is now present. PDF export deliberately returns a configuration error until a licensed Devanagari-capable TTF is supplied via PDF_FONT_PATH. DOCX names a configurable font but does not embed a font file. Latest confirmed main CI run #92 (run ID `47047807367`) passed both `php-lint` and `python-tests`. PR #7 CI run #93 (run ID `47047992760`) also passed both jobs, but the PR remains a draft and has not been merged. This does not prove actual PHP-to-worker integration or Bodhan model inference. No actual Bodhan model inference, multilingual accuracy benchmark, or PHP-to-worker end-to-end test has been verified. The repository still does not contain a verified end-to-end OCR demo. CI results must be checked after GitHub runs it. No production deployment has been performed.

## Client demo release gate

A client-facing demo is **not yet verified**. Do not present this branch as a working end-to-end product until all checks below pass in one connected environment:

- [ ] Confirm the exact Bodhan snapshot and its dependency/runtime compatibility. The current `ocr-service/requirements.txt` intentionally does not install PyTorch or Bodhan's model-specific dependencies; the worker runbook documents this gap.
- [ ] Run real OCR through the internal worker using a client-approved sample; retain the raw output.
- [ ] Call the PHP `POST /api/convert` route and verify it returns that real worker output.
- [ ] Edit/review the returned text and explicitly approve it; verify unapproved export is rejected.
- [ ] Generate DOCX and PDF through PHP `POST /api/export`; verify actual downloaded files open and preserve Marathi/Hindi shaping, paragraphs, and reading order.
- [ ] Verify the PHP response's Base64 artifact handling in the intended client integration. The current API returns Base64 JSON; it does not itself provide download URLs.
- [ ] Run integration tests with the PHP API and worker connected; record exact commands, environment versions, and results.

Do not use Colab as a permanent public worker. A Colab runtime is temporary and must not be exposed through an unrestricted tunnel. A demo using Colab is acceptable only as a controlled, temporary technical demonstration with private access and explicit client understanding of its limitations.

## Audit notes

- The current worker health route is liveness-only; it does not prove model readiness.
- The current automated tests validate worker behavior and DOCX text extraction, but do not run Bodhan inference or the PHP-to-worker path.
- PDF generation code embeds a configured TTF, but ReportLab TTF embedding alone does not establish correct Indic shaping. Verify with actual Marathi/Hindi sample PDFs in target readers before claiming support.
- The current implementation is backend-only. No client frontend is included in this scope.
