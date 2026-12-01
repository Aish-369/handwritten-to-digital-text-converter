# Implementation status

Last updated: 2026-12-01

## Repository and delivery

- [x] Initial project documentation committed.
- [x] Isolated implementation branch created: `implementation/phase-1-foundation`.
- [x] PHP front controller committed with exactly two client routes.
- [x] Internal Python worker scaffold committed.
- [x] GitHub Actions CI workflow added.
- [ ] Merge implementation branch after CI and code review pass.

## PHP API

- [x] Bearer token gate.
- [x] Upload presence, size, and MIME validation.
- [x] Internal worker bearer token.
- [x] Export approval and format validation.
- [x] PHP syntax check in GitHub Actions CI.
- [ ] PHP-to-worker integration tests in a deployed-like environment.
- [ ] Private durable upload/job storage and lifecycle cleanup.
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
- [x] Serialize GPU OCR inference by default and bound aggregate PDF render pixels.
- [ ] Add deployment-level request/job deadlines, queueing, and load tests.

## Export

- [x] DOCX generation code for approved text (font rendering still needs Office verification).
- [x] Searchable PDF generation code with embedded configured Unicode TTF (font asset/runtime still pending).
- [x] Artifact response design uses the existing export route and Base64 payloads.
- [ ] Test actual output files in office/PDF readers.

## Important truth-in-status

DOCX/PDF generator code is now present. PDF export deliberately returns a configuration error until a licensed Devanagari-capable TTF is supplied via PDF_FONT_PATH. DOCX names a configurable font but does not embed a font file. GitHub Actions run 46682698387 passed both `php-lint` and `python-tests` jobs, including the current test suite. This does not prove actual PHP-to-worker integration or Bodhan model inference. No actual Bodhan model inference, multilingual accuracy benchmark, or PHP-to-worker end-to-end test has been verified. The repository still does not contain a verified end-to-end OCR demo. CI results must be checked after GitHub runs it. No production deployment has been performed.
