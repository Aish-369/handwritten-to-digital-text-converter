# Local server runbook (demo)

This project uses two separate processes. Start both from the repository root in separate terminals.

## 1. Python OCR worker

Use Python 3.12 for the repository CI-compatible environment. Create and activate a virtual environment, then install:

```powershell
cd ocr-service
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
$env:OCR_WORKER_TOKEN = "replace-with-a-long-random-secret"
$env:BODHAN_MODEL_PATH = "C:\path\to\indic-ocr\snapshot"
uvicorn app.main:app --host 127.0.0.1 --port 8001
```

**Important:** the current `requirements.txt` does not install PyTorch or Bodhan IndicOCR dependencies. The worker will return `503 OCRNotConfigured` until those exact tested dependencies and the model snapshot are installed. Do not assume the Colab snapshot exists on this computer.

## 2. PHP API

In a second terminal, from the repository root:

```powershell
cd backend
$env:API_ACCESS_TOKEN = "replace-with-a-different-long-random-secret"
$env:OCR_WORKER_TOKEN = "same-secret-as-worker"
$env:OCR_WORKER_URL = "http://127.0.0.1:8001"
php -S 127.0.0.1:8000 -t public
```

This PHP built-in server is for local development/demo only, not production hosting.

## 3. Postman

Import `docs/postman/DocuMind.postman_collection.json`. Set collection variables:

- `baseUrl`: `http://127.0.0.1:8000`
- `apiToken`: the exact value configured in `API_ACCESS_TOKEN`

Run the Convert request with a JPEG/PNG/PDF selected in its `file` form-data field. Review and correct the returned text manually. Then run Export with `approved: true` and the corrected text.

Expected negative check: Export without approval returns HTTP 422.

## 4. Colab GPU mode

Colab is a temporary OCR runtime, not permanent hosting. The PHP API requires an HTTPS worker URL for any non-loopback host. If using a temporary tunnel, protect it with the worker bearer token, do not publish the URL/token, and shut the tunnel/runtime down after the demo. Never expose the worker without authentication.

## Current limitations

- Bodhan model dependencies are not part of `requirements.txt` yet; model weights are not committed.
- A live PHP-to-worker OCR request has not yet been verified in this repository.
- PDF export requires a licensed Devanagari-capable TTF configured with `PDF_FONT_PATH`.
- DOCX/PDF Marathi/Hindi shaping and page layout still need visual verification.
- No durable job/upload/download storage is implemented; export payload currently returns generated file content in the API response.


## Deployment security checklist (before any public pilot)

The commands above are for local demonstration only. A public deployment is **not currently certified as production-ready**. Before exposing the PHP API:

1. Put the PHP API behind a maintained HTTPS reverse proxy/web server. Do not use PHP's built-in server for public traffic.
2. Set the web server's request-body limit to at least the intended upload limit plus multipart overhead, but keep it bounded. PHP's `upload_max_filesize` and `post_max_size` must also be bounded and consistent with `MAX_UPLOAD_MB`; PHP parses multipart uploads before the front controller can inspect them.
3. Keep `upload_tmp_dir` outside the web root, restrict filesystem permissions, monitor disk usage, and configure temporary-file cleanup.
4. Keep the Python worker on loopback or a private network. Do not publish port 8001, and do not use an unrestricted tunnel. If a private HTTPS endpoint is unavoidable, retain worker-token authentication and restrict network ingress to the PHP service.
5. Generate separate high-entropy secrets for `API_ACCESS_TOKEN` and `OCR_WORKER_TOKEN`. Store them in the deployment secret manager/environment, never in source control, browser code, Postman exports, or logs. Rotate them if exposed.
6. The API token is a server-to-server integration credential, not end-user authentication. For a multi-user product, the client's application backend must authenticate users, authorize access to each user's documents, enforce quotas/rate limits, and call this API server-side. Never send `API_ACCESS_TOKEN` to a browser.
7. Configure edge/proxy rate limits, connection/body timeouts, request-size limits, and monitoring. The PHP API itself does not provide per-user quotas or durable job ownership.
8. Use private storage with retention/deletion rules if durable uploads or generated files are added. The current API returns generated files inline as Base64; it does not provide durable job/download storage.
9. Verify the actual Bodhan model dependencies, model license, GPU/CPU capacity, font license, Marathi/Hindi shaping, and sample-document layout before a client pilot. A green CI run does not verify real model inference or visual document fidelity.
10. Run the API/worker integration checks with the exact deployment configuration before sharing a client URL. Do not describe the OCR output as final until a human reviews and approves it.

## PHP upload settings

For a local setup, inspect the active PHP configuration with `php --ini` and `php -i`. For a hosted setup, configure the PHP-FPM/web-server pool rather than relying on a developer shell's environment. Keep these limits aligned:

- `upload_max_filesize`: no larger than the intended per-file upload limit.
- `post_max_size`: slightly larger than `upload_max_filesize` to allow multipart overhead, but still bounded.
- Web server/reverse-proxy body limit: bounded and consistent with `post_max_size`.
- `MAX_UPLOAD_MB`: application-level limit applied after PHP has accepted and parsed the multipart request.

These settings do not replace the worker's own upload, page-count, and pixel-budget checks.
