# DocuMind — Hugging Face demo and Windows client compatibility

## Deployment boundary

For the temporary demo, Hugging Face Spaces hosts the Python OCR worker over HTTPS. The PHP API remains the only public client API and forwards requests to the Space using the private worker bearer token.

```text
Client browser on Windows 10/11
        |
        | HTTPS: POST /api/convert or /api/export
        v
PHP API host (public; must be deployed separately)
        |
        | HTTPS + OCR_WORKER_TOKEN
        v
Hugging Face Space (Python FastAPI worker)
        |
        v
Bodhan IndicOCR model + PDF/DOCX generator
```

The Windows client does not install Python, PyTorch, CUDA, Bodhan weights, PHP, or Composer. The client uses the client application in an up-to-date browser (Edge or Chrome). The browser talks only to the PHP API; it must never receive either server secret or call the internal worker routes directly.

**Important:** Hugging Face hosting the worker does not automatically host the PHP API or the client UI. Those are separate deployment responsibilities. Do not point the PHP API URL at the Space URL.

## Hugging Face Space configuration

Use a Docker Space for the FastAPI worker. The Space must listen on `0.0.0.0:7860` and declare `app_port: 7860` in the Space README metadata. Keep the Space private if the account/workflow permits server-to-server access; if the PHP host cannot reach a private Space with the chosen auth flow, keep the endpoint protected with a long random worker token and restrict access as much as the plan allows.

Add these as Space **Secrets**, not Git files or public Variables:

- `OCR_WORKER_TOKEN`: long random secret; same value is configured only on the PHP host as `OCR_WORKER_TOKEN`.
- Any private model repository token, only if the model repository is gated.

Add non-secret Space Variables as needed:

- `BODHAN_MODEL_PATH`: runtime path where the exact approved snapshot is available.
- `PDF_FONT_PATH`: path to a licensed Devanagari-capable TTF available in the container.
- `DOCX_FONT_NAME`: installed font family name.
- `MAX_UPLOAD_MB`, `MAX_PDF_PAGES`, `MAX_IMAGE_PIXELS`, `MAX_TOTAL_PDF_PIXELS`: conservative request limits.

Do not upload client handwriting samples, ground truth, or generated documents into the Space repository. Do not commit model weights or credentials.

## Model/runtime release gate

The repository's worker requirements pin the API/document-generation stack only. They do **not** yet pin the complete Bodhan/PyTorch/Transformers runtime for this Space. Do not treat a successful Docker build as proof that OCR works. Before enabling conversion:

1. Pin the exact Bodhan snapshot revision and every model dependency to the versions verified together.
2. Make the model snapshot available at `BODHAN_MODEL_PATH` without committing weights into the application repository.
3. Start the Space and verify `GET /health`.
4. Run an authenticated OCR request with a non-sensitive sample.
5. Verify actual inference, memory use, cold start, PDF/DOCX output, and Marathi/Hindi font shaping.
6. Keep the service in a not-ready state if model initialization fails; never return placeholder OCR text.

The worker's current `/health` endpoint is liveness only. It does not prove the model is loaded or ready. Do not use it as a readiness/accuracy check.

## PHP API host configuration

Configure the PHP host environment (not the Windows browser):

- `OCR_WORKER_URL=https://<space-host>.hf.space`
- `OCR_WORKER_TOKEN=<same-secret-as-HF-space>`
- `API_ACCESS_TOKEN=<separate-client-to-PHP-secret>`

The worker URL must be HTTPS. Keep `API_ACCESS_TOKEN` and `OCR_WORKER_TOKEN` different. Never put either value in frontend JavaScript, Windows configuration files, screenshots, Git, or a public Hugging Face Variable.

The PHP API host must support PHP with cURL, fileinfo, and mbstring, and must allow outbound HTTPS to Hugging Face. Its request timeout and upload limits must be compatible with the Space's cold start and inference time. A PHP server running on a developer's laptop is not a shared client deployment.

## Windows compatibility rules

All server-side code must remain OS-neutral where possible:

- Use Python `pathlib.Path` and `tempfile`; do not hardcode `C:\\...`, `D:\\...`, `/content/drive`, or a developer home directory.
- Read configuration from environment variables. Use `BODHAN_MODEL_PATH` rather than assuming a Colab/Drive path.
- Do not assume a GPU. Select CPU/CUDA at runtime; CPU may be too slow or memory-constrained for the full model.
- Keep uploaded files in private temporary/server storage; never require the Windows client to create server paths.
- Use HTTPS and UTF-8 JSON. Preserve Unicode filenames/text safely; use returned `filename` and `mime_type` when saving exports.
- The Windows frontend must use browser file selection and Blob download (or an equivalent native save dialog); it must not expect Linux paths or local server folders.
- If a local Windows developer setup is provided, use Windows PowerShell commands and a Python virtual environment. This is for development only, not required for the client.

## Windows client acceptance checks

- [ ] Works in current Microsoft Edge and Google Chrome on Windows 10/11.
- [ ] Upload accepts JPEG, PNG, and PDF through the browser file picker.
- [ ] Marathi, Hindi, English, and mixed-script text displays as UTF-8 without mojibake.
- [ ] User can review and correct text before approval/export.
- [ ] PDF and DOCX download with correct filename and MIME type.
- [ ] No Python, CUDA, model download, terminal, API token, or local server setup is required on client Windows machines.
- [ ] Long OCR requests show a useful loading/error state; retry does not silently duplicate or lose user work.
- [ ] Client documents are not stored in public Space logs, Git, or shared model storage.

## Temporary demo limitations

Hugging Face free Spaces may sleep when inactive and may cold-start. Free CPU hardware has limited compute and is not equivalent to the Colab T4 GPU used in earlier experiments. Confirm the current account's Space creation/hardware requirements and pricing before creating the Space; do not enable paid hardware without explicit budget approval. This temporary hosting choice is not a production uptime or privacy guarantee.

References:
- [Hugging Face Docker Spaces](https://huggingface.co/docs/hub/spaces-sdks-docker)
- [Hugging Face Spaces overview: secrets, lifecycle, and hardware](https://huggingface.co/docs/hub/spaces-overview)
