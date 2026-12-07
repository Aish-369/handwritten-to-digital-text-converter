# Security policy

## Reporting a vulnerability
Please do not open a public issue for security problems. Report them privately
through GitHub's "Report a vulnerability" (Security tab) on this repository.

## Scope and handling rules
- Never commit tokens, `.env` files, model weights, private notes or generated documents.
- The internal OCR worker must stay private; only the PHP API is a public boundary.
- The Hugging Face demo is public: do not upload confidential or personal documents.
- OCR output is an AI draft and must be reviewed by a person before export.
