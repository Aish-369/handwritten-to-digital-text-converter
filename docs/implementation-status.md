# Implementation status

Last updated: 2026-12-03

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
- [x] Bound worker response buffering in PHP (PR #10 CI passed; merge still pending).
- [x] Require HTTPS for remote worker URLs; allow HTTP only for loopback and bound worker timeout.
- [ ] Private durable upload/job storage and lifecycle cleanup remain required before production.

## Python worker

- [x] Internal OCR endpoint and bearer authentication.
- [x] Image and PDF input validation/page conversion.
- [x] Lazy Bodhan IndicOCR adapter using the previously tested interfaces.
- [x] Basic security tests.
- [x] Validate PDF magic bytes and reject mismatched declared image/PDF MIME types (PR #9 CI passed; merge still pending).
- [x] Keep inference concurrency at one until target hardware is load-tested.
- [ ] Install and test exact model dependencies in a clean Colab runtime.
- [x] Add reproducible benchmark protocol in `docs/indicocr-benchmark-protocol.md`.
- [ ] Execute OCR on verified Marathi, Hindi, English, and mixed samples.
- [x] Serialize GPU OCR inference by default and bound aggregate PDF render pixels.
- [ ] Add deployment-level request/job deadlines, queueing, and load tests.

## Export

- [x] DOCX generation code for approved text (font rendering still needs Office verification).
- [x] Searchable PDF generation code with embedded configured Unicode TTF (font asset/runtime still pending).
- [x] Artifact response design uses the existing export route and Base64 payloads.
- [x] Exporter parses pipe-delimited Markdown tables into real editable DOCX tables and bordered PDF tables; paragraphs around tables are preserved.
- [x] Preserve approved paragraph edge whitespace in parser/DOCX output (PR #11 CI passed; merge still pending).
- [ ] Verify table export visually with real Bodhan Markdown from a live OCR runtime.
- [ ] Test actual output files in office/PDF readers.

## Important truth-in-status

DOCX/PDF generator code is now present. PDF export deliberately returns a configuration error until a licensed Devanagari-capable TTF is supplied via PDF_FONT_PATH. DOCX names a configurable font but does not embed a font file. Verified GitHub Actions: main run 47047807367 passed both `php-lint` and `python-tests`; PR runs 47047992760, 47048237998, 47048748911, 47048808707, 47049013389, and 47049225863 also passed both jobs. This does not prove actual PHP-to-worker integration or Bodhan model inference. No actual Bodhan model inference, multilingual accuracy benchmark, or PHP-to-worker end-to-end test has been verified. The repository still does not contain a verified end-to-end OCR demo. CI results must be checked after GitHub runs it. The current hardening/documentation changes are still in open draft PRs #7–#12; passing branch CI does not mean they have been merged into `main`. No production deployment has been performed.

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

## Audit notes

- The current worker health route is liveness-only; it does not prove model readiness.
- The current automated tests validate worker behavior and DOCX text extraction, but do not run Bodhan inference or the PHP-to-worker path.
- PDF generation code embeds a configured TTF, but ReportLab TTF embedding alone does not establish correct Indic shaping. Verify with actual Marathi/Hindi sample PDFs in target readers before claiming support.
- The current implementation is backend-only. No client frontend is included in this scope.

## Recent open pull requests (2026-12-03)

- [ ] PR #7: serialized OCR inference and additional auth/format regression tests — CI passed; draft, not merged.
- [ ] PR #8: refresh implementation status — CI passed; draft, not merged.
- [ ] PR #9: upload signature/MIME validation and worker auth hardening — CI passed; draft, not merged.
- [ ] PR #10: bounded PHP worker response buffering — CI passed; draft, not merged.
- [ ] PR #11: approved paragraph whitespace preservation — CI passed; draft, not merged.
- [ ] PR #12: public deployment security checklist — CI passed; draft, not merged.

The PRs above are intentionally not represented as main-branch functionality until merged. PR #7 and #9 overlap on inference concurrency; review/merge ordering must account for that overlap.

## Release blockers requiring external/runtime evidence

1. Bodhan model license terms must be confirmed for the intended client/commercial use.
2. Pin and verify the exact model snapshot, Python/PyTorch/Transformers and model-specific dependencies in a clean target runtime.
3. Run the verified Marathi/Hindi/English/mixed benchmark set and report measured results; do not claim a generic accuracy percentage.
4. Run a connected PHP-to-worker test with authentication, upload, OCR, approval, and export.
5. Visually inspect generated Marathi/Hindi PDF and DOCX in target readers; verify Unicode shaping, line wrapping, tables, and A4 pagination.
6. Confirm target GPU/CPU hardware capacity and cost-free deployment constraints. Colab is temporary and not a permanent hosting plan.
7. Add client-application authentication, per-user authorization, quotas/rate limits, and private document ownership at the client backend before any multi-user public pilot.
