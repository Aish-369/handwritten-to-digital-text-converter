"""Lazy adapter for the previously tested Bodhan AI IndicOCR API.

Model weights are supplied through BODHAN_MODEL_PATH and are never stored in Git.
The adapter deliberately returns model-produced Markdown without rewriting it.
"""
from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image


class OCRNotConfigured(RuntimeError):
    """Raised when model files or runtime dependencies are unavailable."""


def normalize_space_markers(value: str) -> str:
    """Turn the tokenizer's word-boundary marker (U+2581) back into a space.

    It looks like an underscore and was seen in live model output. This is token
    decoding, not text correction: real underscores are left untouched.
    """
    return value.replace("\u2581", " ")


class BodhanIndicOCR:
    def __init__(self, model_path: str | Path | None = None) -> None:
        configured_path = model_path if model_path is not None else os.getenv("BODHAN_MODEL_PATH", "").strip()
        self.model_path = Path(configured_path).expanduser() if configured_path else None
        self._layout_model: Any = None
        self._ocr_pipeline: Any = None

    def load(self) -> None:
        if self._ocr_pipeline is not None:
            return
        if self.model_path is None or not self.model_path.is_dir():
            raise OCRNotConfigured("Set BODHAN_MODEL_PATH to the downloaded IndicOCR model snapshot.")

        required = [
            self.model_path / "idp_types.py",
            self.model_path / "idp_recognizer.py",
            self.model_path / "idp_crops.py",
            self.model_path / "idp_offline.py",
            self.model_path / "weights" / "ocr",
            self.model_path / "weights" / "layout",
        ]
        missing = [str(path) for path in required if not path.exists()]
        if missing:
            raise OCRNotConfigured("IndicOCR snapshot is incomplete: " + ", ".join(missing))

        model_root = str(self.model_path)
        if model_root not in sys.path:
            sys.path.insert(0, model_root)

        # The tested snapshot uses a top-level idp_types import; load it explicitly.
        if "idp_types" not in sys.modules:
            spec = importlib.util.spec_from_file_location("idp_types", self.model_path / "idp_types.py")
            if spec is None or spec.loader is None:
                raise OCRNotConfigured("Could not load IndicOCR idp_types module.")
            module = importlib.util.module_from_spec(spec)
            sys.modules["idp_types"] = module
            spec.loader.exec_module(module)

        try:
            import torch
            from idp_types import CropConfig, DedupConfig, LayoutConfig, RecognizerConfig
            from idp_recognizer import HfRecognizer
            from idp_offline import IndicBlockOCR, IndicDocLayout
        except Exception as exc:
            raise OCRNotConfigured(f"IndicOCR dependencies could not be imported: {type(exc).__name__}") from exc

        if torch.cuda.is_available():
            device = "cuda"
            dtype = "float16"  # Tested T4 hardware does not natively support BF16.
        else:
            device = "cpu"
            dtype = "float32"

        dedup = DedupConfig(nest=True, mode="both", contain=0.9, wrap=0.5, nested=0.7)
        recognizer_config = RecognizerConfig().merged(dtype=dtype, max_tokens=512)
        layout_config = LayoutConfig(conf=0.5, img_size=1024, device=device)

        try:
            recognizer = HfRecognizer(
                ckpt=str(self.model_path / "weights" / "ocr"),
                config=recognizer_config,
                device=device,
                attn_implementation="sdpa",
                batch_size=1,
            )
            self._layout_model = IndicDocLayout(
                ckpt=str(self.model_path / "weights" / "layout"),
                config=layout_config,
                dedup=dedup,
            )
            self._ocr_pipeline = IndicBlockOCR(
                ckpt=str(self.model_path / "weights" / "ocr"),
                config=recognizer_config,
                dedup=dedup,
                crop=CropConfig(),
                backend=recognizer,
            )
        except Exception as exc:
            self._layout_model = None
            self._ocr_pipeline = None
            raise OCRNotConfigured(f"IndicOCR model initialization failed: {type(exc).__name__}") from exc

    def recognize(self, image: Image.Image, image_label: str = "page") -> dict[str, Any]:
        self.load()
        rgb = image.convert("RGB")
        width, height = rgb.size
        try:
            # IndicBlockOCR.run expects a real image path as well as the PageResult.
            # Keep the temporary source private and remove it even if inference fails.
            with tempfile.TemporaryDirectory(prefix="documind-ocr-") as temp_dir:
                image_path = Path(temp_dir) / "page.png"
                rgb.save(image_path, format="PNG")
                # The snapshot's public API accepts an image path and returns PageResult.
                # Pass that layout object directly to the block OCR pipeline.
                layout = self._layout_model.detect(str(image_path))
                result = self._ocr_pipeline.run(str(image_path), layout)
                markdown = getattr(result, "markdown", None)
                if not isinstance(markdown, str):
                    raise RuntimeError("IndicOCR returned no Markdown text.")
                raw_blocks = getattr(result, "blocks", []) or []
                blocks = [block.as_record() if hasattr(block, "as_record") else block for block in raw_blocks]
                markdown = normalize_space_markers(markdown)
                for block in blocks:
                    if isinstance(block, dict) and isinstance(block.get("text"), str):
                        block["text"] = normalize_space_markers(block["text"])
        finally:
            rgb.close()
        return {
            "text": markdown,
            "blocks": blocks,
            "source": "bodhan-ai/indic-ocr",
            "review_required": True,
            "page_width": width,
            "page_height": height,
        }
