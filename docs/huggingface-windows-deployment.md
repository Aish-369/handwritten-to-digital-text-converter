# DocuMind — Hugging Face ZeroGPU demo and Windows client testing

## Immediate testing goal

The immediate requirement is a stable Hugging Face Space URL that the client can open from Windows. Do not use Colab's `gradio.launch(share=True)` URL: that is a temporary tunnel URL.

Create a **Gradio SDK Space with ZeroGPU hardware** for the temporary client demo. The Space URL is tied to the Space repository and remains the same across normal app restarts/rebuilds. The app can still sleep, queue, restart, or be unavailable temporarily; a stable URL is not a 24/7 uptime guarantee.

Hugging Face currently documents ZeroGPU as Gradio-SDK-only. The existing FastAPI worker cannot simply be deployed unchanged as a ZeroGPU Space. Build a small Gradio demo wrapper around the Bodhan inference pipeline. Keep the current FastAPI/PHP service architecture separate for the later integrated application.

## Immediate demo architecture

```text
Client Windows 10/11 (Edge / Chrome)
        |
        | Stable Hugging Face Space URL (HTTPS)
        v
Gradio SDK Space (ZeroGPU)
        |
        | @spaces.GPU-decorated inference callback
        v
Bodhan IndicOCR model
        |
        v
OCR draft + manual correction/review + export
```

This direct Gradio demo is a temporary client-testing surface, not the final PHP API architecture. It must clearly label OCR output as a draft and require human review. Never silently autocorrect, translate, summarize, or invent text.

## ZeroGPU account and quota constraints

Before implementation, confirm the Hugging Face account is eligible to host ZeroGPU: current documentation says a free personal account must be in good standing, have a verified email, and be at least 30 days old. Free personal accounts can host up to two ZeroGPU Spaces.

ZeroGPU usage is quota-limited and shared. Current documentation lists a small daily quota for free users, and the quota/queue is user-tier dependent. A client visitor's usage is also subject to Hugging Face's current access/quota rules. Test with the actual client account and check the current ZeroGPU documentation before promising how many pages or test runs are possible. Never enable paid credits or hardware without explicit budget approval.

References:
- [ZeroGPU documentation and current quota/eligibility](https://huggingface.co/docs/hub/spaces-zerogpu)
- [Spaces overview, visibility, sleep, and lifecycle](https://huggingface.co/docs/hub/spaces-overview)

## Compatibility findings from the current DocuMind branch

The existing Colab benchmark is **not a ZeroGPU dependency lock** and must not be copied into a Space unchanged:

- The recorded Colab run used Python 3.13.x and `torch==2.14.1+cu130` / `torchvision==0.29.1+cu130`. The current ZeroGPU compatibility page documents Python 3.12.12 or 3.10.13 and PyTorch versions from 2.8.0 through 2.13.0. Therefore the recorded Colab pins are outside the currently documented ZeroGPU matrix.
- The current worker adapter loads the recognizer lazily inside `BodhanIndicOCR.load()`, selects its device using ordinary `torch.cuda.is_available()`, and constructs the model on first request. ZeroGPU's documented lifecycle expects CUDA model placement at module initialization and GPU execution inside the decorated callback. The adapter cannot be assumed ZeroGPU-compatible without a dedicated lifecycle implementation and a real inference test.
- The worker's `ocr-service/requirements.txt` intentionally contains the API/export dependencies only; it does not pin the Bodhan model stack. CI therefore verifies the mock-backed worker contract, not model installation or inference.
- The pinned model revision `cd50d301d0e17e8ecb32fc49c8ccbd7914dcfc25` has been exercised in the earlier Colab T4 setup, but its exact install-time dependency resolution has not yet been reproduced under the ZeroGPU-supported Python/PyTorch matrix.

**Decision:** do not create a speculative ZeroGPU lockfile or claim the current adapter is deployable. First reproduce the pinned snapshot's imports and a one-page inference using a ZeroGPU-supported Python/PyTorch combination. If that combination cannot load the pinned snapshot, record the concrete dependency conflict and evaluate a separately versioned adapter/API; do not silently upgrade the model revision.

## ZeroGPU implementation requirements

- Create a **Gradio SDK** Space and select **ZeroGPU** hardware in Space settings.
- Add `spaces` and compatible pinned Gradio/PyTorch/model dependencies.
- GPU-dependent Gradio event handler must be decorated with `@spaces.GPU`; decorate the exact callback registered with Gradio, not only a helper it calls.
- Follow the current ZeroGPU model lifecycle: supported model weights/device placement and GPU work must follow Hugging Face's ZeroGPU guidance. Do not reuse the existing FastAPI adapter's ordinary CUDA detection assumptions without testing them under ZeroGPU.
- Use the Python version and PyTorch versions currently supported by ZeroGPU documentation. Do not assume the current Colab Python 3.13 CPU environment is compatible.
- Keep the exact Bodhan model snapshot revision and runtime dependencies pinned. Do not commit model weights, client notes, ground truth, or generated client documents.
- Add request limits for file size, PDF pages, image pixels, and processing duration.
- Use per-request temporary directories and clean them even after exceptions.
- Do not log uploaded page images or recognized private text.
- Show clear queue/loading/error states and explain that the Space may sleep or wait for a GPU slot.
- A successful Space build is not proof that Bodhan inference works. Run actual inference with non-sensitive sample pages and measure memory, cold start, latency, and output quality.

## Public demo privacy

A public Gradio Space is convenient for a client link, but its app is publicly reachable. Do not upload confidential client notebooks, personal data, or proprietary documents until privacy/access controls are agreed. Use synthetic or explicitly approved non-sensitive test pages first. Hugging Face Protected visibility is plan-dependent; Private Spaces restrict access to collaborators and are not a public client link. Do not place access tokens in the app code or public Space variables.

## Later integrated architecture (not the immediate link)

```text
Windows browser client
        |
        | HTTPS: only two public operations
        v
Separately hosted PHP API
        |
        | Authenticated server-to-server request
        v
Python OCR worker / approved inference service
        |
        v
Human-reviewed document model -> PDF/DOCX export
```

The PHP API is not automatically hosted by the Gradio Space. A shared client application cannot depend on a PHP server running on a developer's laptop. The eventual PHP host must have outbound HTTPS connectivity and keep client/API and worker secrets server-side.

The current FastAPI worker remains a separate service. Do not expose its internal endpoints directly to the browser or assume a Gradio Space is a drop-in replacement for the FastAPI worker.

## Windows browser acceptance test cases

Run these against the deployed Space from a clean Windows 10/11 machine in current Edge and Chrome. These are release gates, not claims that the tests have already passed.

| Test | Expected result |
|---|---|
| Open the Space URL in Edge and Chrome | Page loads without installing software or browser extensions |
| Upload JPG and PNG | Browser picker accepts supported image files; unsupported types receive a clear message |
| Upload a multi-page PDF | Pages are processed in order; page-limit errors are explicit |
| Use filenames containing spaces, Marathi/Hindi characters, and parentheses | Upload succeeds; no path or encoding error |
| Process a large/invalid image or damaged PDF | A bounded, readable error is shown; browser does not remain in an endless loading state |
| Review recognized Devanagari text | Marathi/Hindi characters remain Unicode text and are editable |
| Export PDF and DOCX | Browser downloads actual files; no Linux path is shown to the user |
| Open exports in Windows Word and Edge PDF viewer | Text is selectable/searchable; glyphs, matras, conjuncts, page breaks, and tables are visually checked |
| Refresh or run a second job | No previous user's document or text appears in the next session |
| Interrupt a request | Temporary files are cleaned up and the UI recovers with a clear error |

The browser tests must use synthetic or client-approved non-sensitive pages until privacy, retention, and access controls are agreed. Do not test by uploading confidential notebooks to a public Space.

## Windows client requirements

- Works in current Microsoft Edge and Google Chrome on Windows 10/11.
- Client needs only a browser and internet access; no Python, CUDA, PyTorch, PHP, Composer, model download, terminal, or local server.
- Browser file picker accepts supported image/PDF types.
- Marathi, Hindi, English, and mixed-script output displays as UTF-8.
- OCR output is editable/reviewable before approval/export.
- PDF/DOCX download uses browser download handling, not a server filesystem path.
- Long jobs show a useful waiting/error state; retry does not silently lose work.
- Validate PDF/DOCX shaping in the actual Windows readers used by the client.

## Windows development compatibility

For local developer tooling only:
- Use `pathlib.Path` and `tempfile`; do not hardcode Windows drive letters, Colab Drive paths, or developer home directories.
- Read model/font paths and limits from environment variables.
- Keep CPU fallback for local diagnostics, but do not imply CPU is fast enough for production inference.
- Keep UTF-8 handling and safe filenames cross-platform.
- Use PowerShell instructions for Windows local development.

## Release gates

- [ ] Confirm ZeroGPU eligibility and current quota on the owner's Hugging Face account.
- [ ] Create Gradio ZeroGPU Space with a stable repository URL.
- [ ] Pin compatible Python, PyTorch, Gradio, spaces, Transformers, and Bodhan dependencies.
- [ ] Verify exact Bodhan snapshot loading and actual ZeroGPU inference.
- [ ] Test Marathi, Hindi, English, and mixed script on approved non-sensitive samples.
- [ ] Report CER/WER with real ground truth and sample counts; do not invent missing labels.
- [ ] Test multi-page PDFs, file limits, error handling, and temporary-file cleanup.
- [ ] Verify client browser use on Windows 10/11.
- [ ] Inspect Marathi/Hindi shaping in generated PDF and DOCX.
- [ ] Confirm privacy, visibility, data retention, and model/font licensing before client confidential data or production use.

The stable Space URL solves the expiring-tunnel problem only. It does not certify OCR accuracy, uptime, privacy, integrated PHP API availability, or production readiness.
