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


class BodhanIndicOCR:
    def __init__(self, model_path: str | Path | None = None) -> None:
        self.model_path = Path(model_path or os.getenv("BODHAN_MODEL_PATH", "")).expanduser()
        self._layout_model: Any = None
        self._ocr_pipeline: Any = None

    def load(self) -> None:
        if self._ocr_pipeline is not None:
            return
        if not str(self.model_path) or not self.model_path.is_dir():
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
        from idp_types import PageResult

        rgb = image.convert("RGB")
        # IndicBlockOCR.run expects a real image path as well as the PageResult.
        # Keep the temporary source private and remove it even if inference fails.
        with tempfile.TemporaryDirectory(prefix="documind-ocr-") as temp_dir:
            image_path = Path(temp_dir) / "page.png"
            rgb.save(image_path, format="PNG")
            # Confirmed API in the tested snapshot: layout detection is exposed on backend.detect.
            blocks = self._layout_model.backend.detect(rgb)
            page = PageResult(
                image=str(image_path),
                width=rgb.width,
                height=rgb.height,
                blocks=blocks,
            )
            result = self._ocr_pipeline.run(str(image_path), page)
            markdown = getattr(result, "markdown", None)
            if not isinstance(markdown, str):
                raise RuntimeError("IndicOCR returned no Markdown text.")
        return {
            "text": markdown,
            "source": "bodhan-ai/indic-ocr",
            "review_required": True,
            "page_width": rgb.width,
            "page_height": rgb.height,
        }
