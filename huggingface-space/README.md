---
title: DocuMind Deploy
emoji: 🦀
colorFrom: yellow
colorTo: indigo
sdk: gradio
sdk_version: 6.33.0
python_version: '3.12'
app_file: app.py
pinned: false
---

# DocuMind Hugging Face Space demo

Copy of the files running in the `Aishhh369/DocuMind_Deploy` Space.
Flow: upload an image, convert, review and edit, approve, download PDF, DOCX or PNG.

Setup: select ZeroGPU hardware, accept access to `bodhan-ai/indic-ocr`, and add
an `HF_TOKEN` secret in the Space settings. Never commit the token.

This demo is separate from the PHP API and Python worker in this repository.
Check the model license before offering it as a service.
