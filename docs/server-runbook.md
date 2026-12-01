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
