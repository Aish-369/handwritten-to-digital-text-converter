# DocuMind — Client Handover Guide

## Product scope
DocuMind converts handwritten notebook images and PDFs into editable DOCX and searchable A4 PDF drafts for Marathi, Hindi, English, and mixed Marathi-English. OCR output is a draft, not ground truth. A person must review and approve the text before export. The backend repository does not include the client-facing editor.

## Workflow
1. Client application submits one JPEG, PNG, or PDF to the PHP API.
2. PHP validates the request and forwards it to the authenticated private Python worker.
3. Worker returns page-ordered OCR text and a schema-versioned structured document.
4. Client application displays text, headings, lists, and tables for human correction.
5. User explicitly approves the corrected document.
6. Client application sends the approved document to the export API.
7. API returns PDF and/or DOCX content as Base64 JSON. The client decodes and saves the files; permanent download URLs are not currently provided.

## Public API
Exactly two client-facing operations are defined. Never call the internal Python routes from a browser.

### Convert
- POST /api/convert
- Authorization: Bearer API_ACCESS_TOKEN
- Content type: multipart/form-data
- File field: file
- Supported files: JPEG, PNG, PDF
- Default upload limit: 15 MB; PDF defaults: 20 pages, 30 million pixels/page, 60 million aggregate render pixels.

Example:
    curl -X POST http://127.0.0.1:8000/api/convert -H "Authorization: Bearer $API_ACCESS_TOKEN" -F "file=@sample-notes.pdf"

Success response contains data.conversion_id, data.status = review_required, data.review_required = true, data.pages[] and a combined data.document. Each page includes raw OCR text and a page-level structured document. Actual text and block counts depend on the model and source document.

### Export
- POST /api/export
- Authorization: Bearer API_ACCESS_TOKEN
- Content type: application/json
- Required: approved=true and formats containing pdf, docx, or both.
- Provide either document (recommended) or legacy text.

Example request:
    {
      "approved": true,
      "formats": ["docx", "pdf"],
      "document": {
        "schema_version": "1.0",
        "pages": [{
          "page_number": 1,
          "blocks": [
            {"type": "heading", "text": "धडा १", "level": 1},
            {"type": "paragraph", "text": "मान्य केलेला मजकूर."},
            {"type": "list_item", "list_type": "ordered", "text": "पहिली बाब"},
            {"type": "list_item", "list_type": "bullet", "text": "नोंद"},
            {"type": "table", "table": {"rows": [
              [{"text": "नाव", "is_header": true}, {"text": "गुण", "is_header": true}],
              [{"text": "अमित"}, {"text": "९०"}]
            ]}}
          ]
        }]
      }
    }

Success response contains data.status = generated and data.files[]. Each file has format, filename, mime_type, and content_base64. Decode the Base64 content and save it with the returned filename and MIME type.

## Structured document rules
- Pages are 1-based and retained in source order; blocks retain reading order.
- Supported blocks: heading, paragraph, list_item, table, table_candidate.
- Heading level is 1–6. List type is bullet or ordered; omitted values default to bullet for compatibility.
- Tables contain rows of cells. Cell text is a string; is_header is optional; row_span and col_span are 1–32.
- table_candidate means a table-like region was detected but explicit cell boundaries were unavailable. A reviewer must structure it before export; unresolved candidates are rejected.
- Bounding boxes and confidence are optional. Never invent coordinates or confidence values.
- Preserve the original script and wording. Do not auto-correct, translate, summarize, or guess illegible words.

## Document formatting
Generators target A4 portrait with standard margins and readable body text. Headings use a visual hierarchy. Ordered and bulleted lists are represented as actual list paragraphs in DOCX and numbered/bulleted text in PDF. DOCX tables are native editable tables. PDF tables are searchable text with borders; only explicitly marked header rows are shaded/repeated. Original source-page boundaries are preserved as page breaks.

Indic-language rendering remains a release gate. Configure a licensed Devanagari-capable TTF using PDF_FONT_PATH and an installed DOCX font using DOCX_FONT_NAME. Font registration alone does not prove correct Marathi/Hindi shaping. Inspect actual output in the client's target readers.

## Configuration and local demo
PHP environment: API_ACCESS_TOKEN (client-to-PHP secret), OCR_WORKER_URL, OCR_WORKER_TOKEN (separate PHP-to-worker secret), MAX_UPLOAD_MB, MAX_EXPORT_REQUEST_MB, MAX_WORKER_RESPONSE_MB, WORKER_TIMEOUT_SECONDS.

Python worker environment: OCR_WORKER_TOKEN, BODHAN_MODEL_PATH, PDF_FONT_PATH, DOCX_FONT_NAME, MAX_UPLOAD_MB, MAX_PDF_PAGES, MAX_IMAGE_PIXELS, MAX_TOTAL_PDF_PIXELS.

Start Python worker in one terminal:
    cd ocr-service
    py -3.12 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install -r requirements.txt
    $env:OCR_WORKER_TOKEN = "long-random-worker-secret"
    $env:BODHAN_MODEL_PATH = "C:\path\to\compatible\indic-ocr\snapshot"
    uvicorn app.main:app --host 127.0.0.1 --port 8001

Start PHP in a second terminal:
    cd backend
    $env:API_ACCESS_TOKEN = "different-long-random-api-secret"
    $env:OCR_WORKER_TOKEN = "same-worker-secret-as-python"
    $env:OCR_WORKER_URL = "http://127.0.0.1:8001"
    php -S 127.0.0.1:8000 -t public

These are local-demo commands. requirements.txt does not install the model-specific Bodhan/PyTorch dependencies; use the exact tested model runtime and snapshot. Without them, OCR must return not-configured, not fabricated text. PHP built-in server is not for public hosting.

## Privacy and deployment
- Keep uploads, temporary page images, model files, and generated documents outside the public web root.
- Never commit client scans, ground truth, model weights, credentials, or generated documents.
- API_ACCESS_TOKEN is a server integration credential, not end-user identity. In a multi-user app, the client's backend must authenticate users and authorize document access.
- Keep the Python worker private. Never expose port 8001 or an unrestricted tunnel.
- Current API does not provide durable per-user jobs, quotas, retention/deletion automation, or permanent download URLs.
- Colab is temporary demo compute, not permanent hosting or an uptime guarantee.
- Confirm Bodhan model permission/licensing for the intended client-hosted/commercial use.
- Do not promise accuracy until benchmarked against independently verified client handwriting.

## Client demo acceptance checklist
- [ ] Exact Bodhan snapshot and compatible dependencies load in the selected runtime.
- [ ] Real client-approved samples are processed and raw outputs retained privately.
- [ ] CER/WER and sample counts are reported separately for Marathi, Hindi, English, and mixed samples.
- [ ] PHP convert route reaches the live worker.
- [ ] Client review UI supports text and table-cell correction.
- [ ] Export without explicit approval is rejected.
- [ ] DOCX/PDF open in target readers and preserve page order, headings, paragraphs, lists, tables, and page boundaries.
- [ ] Marathi/Hindi shaping and mixed-script output are visually verified.
- [ ] HTTPS, secrets, private worker networking, upload limits, and retention rules are configured.
- [ ] Model and font licensing is confirmed.

Passing automated tests proves only covered code paths. It does not prove live Bodhan inference, PHP/worker integration, multilingual accuracy, Indic shaping, or production readiness.
