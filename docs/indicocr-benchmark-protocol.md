# DocuMind IndicOCR benchmark protocol

This benchmark is an evaluation harness, not a claim that OCR is accurate or production-ready. Run `notebooks/documind_bodhan_benchmark.ipynb` in Colab for the pinned snapshot workflow. The standalone scoring helpers are in `ocr-service/benchmark_metrics.py`.

## Objective

Evaluate the pinned `bodhan-ai/indic-ocr` snapshot on the project's own verified handwriting samples in four buckets:

- Marathi
- Hindi
- English
- Mixed Marathi-English

Do not translate, normalize spelling, autocorrect, or silently repair model output before scoring.

## Required dataset layout

Keep the private handwriting dataset outside Git. Use this layout in the Colab runtime:

```text
benchmark_dataset/
  raw_images/
    marathi/
    hindi/
    english/
    mixed/
  ground_truth/
    <image-stem>.txt
```

Each ground-truth text file must contain the exact human-verified transcription for the matching image stem. Do not score samples whose ground truth is marked draft, unclear, or unverified. Keep a separate manifest with columns: image_path, language, ground_truth_path, verification_status, writer_id.

## Reproducibility requirements

1. Record the Hugging Face model repository and exact snapshot commit. The current notebook pins `cd50d301d0e17e8ecb32fc49c8ccbd7914dcfc25`.
2. Record Python, PyTorch, Transformers, CUDA, GPU name, and package versions.
3. Record image dimensions and inference duration per sample.
4. Save raw model output unchanged as UTF-8.
5. Never overwrite ground truth or raw OCR output during evaluation.
6. Run the same sample set and model revision when comparing changes.

## Metrics

Report metrics separately for each language and overall:

- Character Error Rate (CER): edit_distance(reference, hypothesis) / number_of_reference_characters.
- Word Error Rate (WER): word-level edit_distance(reference, hypothesis) / number_of_reference_words.
- Exact-match rate: percentage of samples whose output matches the reference exactly after only the explicitly documented whitespace policy.
- Empty-output rate and per-sample inference failures.
- Median and p95 inference time.

For Indic scripts, compute CER on Unicode code points and additionally document any grapheme-cluster metric used. Do not strip matras, punctuation, or diacritics. Do not use normalization that hides spelling errors; if NFC normalization is reported, publish raw and NFC scores separately.

## Human review

For every sample, retain:

- original image
- exact verified ground truth
- raw OCR output
- side-by-side human review notes
- list of uncertain/missing/extra/substituted words

A model confidence value must only be reported if the model actually returns a calibrated or documented confidence score. Do not invent confidence.

## Release gates

The OCR component is not accepted until:

- all four language buckets have verified samples;
- no sample is silently omitted;
- failures and empty outputs are included in the report;
- the client-approved quality thresholds are agreed and met;
- a human reviewer confirms reading order and preservation of paragraphs/lists;
- a repeat run on the pinned environment produces reproducible results.

No universal accuracy threshold is assumed in this protocol. Agree thresholds with the client based on the actual use case and benchmark evidence.

## Important limitations

- This protocol does not itself execute IndicOCR.
- A successful import or model load is not proof of handwriting accuracy.
- A benchmark on a small sample is not proof of generalization to unseen writers.
- Colab sessions are temporary and are not a production inference server.


## Model license and hosted-service gate

The current IndicOCR model card describes the Indic Open Model License v1.0. It states that running inference and self-hosting are no-cost, but hosting the model as an API or hosted service that other people or companies call directly requires Bodhan AI's written sign-off unless a stated exception applies. Before DocuMind exposes a client-accessible hosted OCR service, obtain and retain written confirmation that the intended client deployment is permitted. Do not interpret "free weights" as automatic permission for every hosted-service arrangement. Review the full license, not only the plain-language summary.
