# Colab GPU worker setup (temporary demo)

This procedure reuses the existing Hugging Face cache when it is present. It does not commit model weights or credentials.

## 1. Confirm the cached snapshot

Run in a Colab cell:

```python
from pathlib import Path
from huggingface_hub import snapshot_download

MODEL_PATH = Path(snapshot_download("bodhan-ai/indic-ocr"))
print("Model snapshot:", MODEL_PATH)
for required in ["idp_types.py", "idp_recognizer.py", "idp_crops.py", "idp_offline.py",
                 "weights/ocr", "weights/layout", "install.sh"]:
    assert (MODEL_PATH / required).exists(), f"Missing model file: {required}"
```

If Hugging Face asks you to accept the model terms or authenticate, do that in the Colab session. Do not paste an access token into GitHub or Postman.

## 2. Install the model's own pinned runtime

The model repository ships an installer that selects compatible dependencies for the active runtime. Use it rather than guessing PyTorch/Transformers versions:

```bash
%%bash
set -euo pipefail
MODEL_PATH="$(python -c 'from huggingface_hub import snapshot_download; print(snapshot_download("bodhan-ai/indic-ocr"))')"
cd "$MODEL_PATH"
bash ./install.sh
```

This step can take time and may need a runtime restart if the installer reports that core packages changed. After restart, repeat the snapshot path cell and confirm imports.

## 3. Start the internal worker

The project worker expects the tested snapshot modules and weights. Run this in a Colab cell after installing dependencies:

```python
import os
from pathlib import Path
from huggingface_hub import snapshot_download

os.environ["BODHAN_MODEL_PATH"] = snapshot_download("bodhan-ai/indic-ocr")
os.environ["OCR_WORKER_TOKEN"] = "SET_A_LONG_RANDOM_SECRET_FOR_THIS_SESSION"
os.environ["MAX_UPLOAD_MB"] = "15"
os.environ["MAX_PDF_PAGES"] = "20"
print("Worker model path configured:", Path(os.environ["BODHAN_MODEL_PATH"]).is_dir())
```

Then start Uvicorn in a background process or a dedicated cell:

```bash
!nohup uvicorn app.main:app --app-dir /content/handwritten-to-digital-text-converter/ocr-service --host 0.0.0.0 --port 8001 > /content/documind-worker.log 2>&1 &
```

**Important:** clone/check out the project's intended branch into `/content/handwritten-to-digital-text-converter` first, or adjust `--app-dir` to the actual `ocr-service` folder. Never assume that path exists without checking it.

## 4. Connect through an authenticated HTTPS tunnel

The PHP API refuses remote plain HTTP worker URLs. Use a temporary HTTPS tunnel only for the demo, and keep the worker bearer token private. Configure the PHP host with:

- `OCR_WORKER_URL`: the tunnel's HTTPS origin (no path/query/fragment)
- `OCR_WORKER_TOKEN`: exactly the same secret set in Colab
- `API_ACCESS_TOKEN`: a different secret for Postman

The worker still enforces `Authorization: Bearer <OCR_WORKER_TOKEN>`. Do not expose the URL/token publicly, and terminate the tunnel and Colab runtime after testing.

## 5. Readiness and first request

`GET /health` is only a liveness check; it does not prove model weights loaded. The first authenticated `POST /internal/ocr` request is the real model initialization/inference check. The public client request should go through PHP `POST /api/convert`, not directly to the internal worker.

## Known limitations

- Colab is ephemeral and may disconnect; this is not production hosting.
- The model's handwriting quality varies by writer; every output must be manually reviewed.
- The model card describes IndicOCR as a work in progress for handwriting. No accuracy guarantee is implied.
- Export still requires a configured Unicode Devanagari TTF font for PDF. DOCX output also needs visual verification in the target office suite.
- The project currently returns generated file content as Base64; it does not yet provide durable file storage or download URLs.
