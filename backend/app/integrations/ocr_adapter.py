import asyncio
import os
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
import numpy as np

# Set threading limits BEFORE importing easyocr or PyTorch to prevent C-extension OpenMP deadlocks on macOS ARM64
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"
os.environ["VECLIB_MAXIMUM_THREADS"] = "1"
os.environ["NUMEXPR_NUM_THREADS"] = "1"

from app.core.exceptions import OCRProcessingError
from app.core.logging import logger
from app.integrations.base import BaseOCRAdapter
from app.integrations.teammate_modules.ocr.text_parser import (
    SUPPORTED_FIBRES,
    normalize_text,
    parse_composition,
    preprocess_image_array,
)
from app.schemas.response import OCRCompositionItem, OCRResult
from app.services.image_service import ProcessedImage


class OCRAdapter(BaseOCRAdapter):
    """Adapter wrapping Harshit's Clothing Label OCR model and parser."""

    def __init__(
        self,
        ocr_reader: Optional[Any] = None,
        custom_parser: Optional[Callable[[str], Dict[str, List[float]]]] = None,
        custom_extractor: Optional[Callable[[ProcessedImage], OCRResult]] = None,
        init_timeout_seconds: float = 25.0,
    ):
        self._reader = ocr_reader
        self._parser = custom_parser or parse_composition
        self._custom_extractor = custom_extractor
        self._easyocr_available = False
        self._initialized = False
        self._init_timeout_seconds = init_timeout_seconds
        self._init_lock = threading.Lock()

    def _check_local_model_weights(self) -> bool:
        """Check whether required EasyOCR craft and recognition weights exist locally."""
        home_dir = Path.home() / ".EasyOCR" / "model"
        craft_path = home_dir / "craft_mlt_25k.pth"
        rec_path = home_dir / "english_g2.pth"
        return craft_path.is_file() and rec_path.is_file()

    def _allow_model_download(self) -> bool:
        """Whether the first OCR initialization may download model weights."""
        override = os.getenv("OCR_ALLOW_MODEL_DOWNLOAD")
        if override is not None:
            return override.strip().lower() in {"1", "true", "yes", "on"}
        try:
            from app.core.config import settings

            return bool(settings.OCR_ALLOW_MODEL_DOWNLOAD)
        except Exception:  # pragma: no cover - configuration import failure
            return False

    def _init_reader_worker(self, allow_download: bool = False, model_dir: Optional[Path] = None):
        """Worker function running EasyOCR Reader initialization.

        Downloads are disabled by default: weights must already be present
        locally so an ordinary user request never triggers a large model
        download. Set OCR_ALLOW_MODEL_DOWNLOAD=true on a fresh host to fetch
        the detection/recognition weights during the first initialization.
        """
        import easyocr
        kwargs: Dict[str, Any] = {"gpu": False, "download_enabled": allow_download}
        if model_dir is not None:
            kwargs["model_storage_directory"] = str(model_dir)
        return easyocr.Reader(["en"], **kwargs)

    def _ensure_reader(self) -> None:
        """Lazy-load the EasyOCR reader exactly once, with a bounded wait.

        A daemon thread is used (not a ThreadPoolExecutor) because executor
        shutdown waits for the worker, which would defeat the timeout and hang
        the request. If the wait expires the reader is marked unavailable for
        this process; the background thread cannot block interpreter exit.
        """
        with self._init_lock:
            if self._initialized:
                return
            self._initialized = True

            if self._reader is not None:
                self._easyocr_available = True
                return

            try:
                import easyocr  # noqa: F401
            except ImportError:
                logger.warning(
                    "EasyOCR package is not installed. OCR will run in parser-only mode."
                )
                self._easyocr_available = False
                return

            allow_download = self._allow_model_download()
            if not self._check_local_model_weights() and not allow_download:
                logger.warning(
                    "EasyOCR weights (craft_mlt_25k.pth / english_g2.pth) are not present in "
                    "~/.EasyOCR/model/. Downloads are disabled during requests; OCR will report "
                    "itself unavailable instead of inventing text."
                )
                self._easyocr_available = False
                return
            if not self._check_local_model_weights():
                logger.warning(
                    "EasyOCR weights are missing and OCR_ALLOW_MODEL_DOWNLOAD is enabled; "
                    "downloading craft_mlt_25k.pth and english_g2.pth on this first initialization."
                )

            init_timeout = float(
                os.getenv(
                    "OCR_INIT_TIMEOUT_SECONDS",
                    os.getenv(
                        "EASYOCR_INIT_TIMEOUT_SECONDS", self._init_timeout_seconds
                    ),
                )
            )
            logger.info(
                "Initializing EasyOCR reader for English care labels (%.0fs max wait)...",
                init_timeout,
            )

            outcome: Dict[str, Any] = {}

            def _init() -> None:
                try:
                    reader = self._init_reader_worker(allow_download=allow_download)
                    outcome["reader"] = reader
                    # Adopt a late success: if the caller already gave up waiting,
                    # a later request can still use this reader instead of the
                    # process being stuck in "unavailable" forever.
                    self._reader = reader
                    self._easyocr_available = True
                except Exception as exc:  # pragma: no cover - environment dependent
                    outcome["error"] = exc

            worker = threading.Thread(target=_init, name="easyocr-init", daemon=True)
            worker.start()
            worker.join(timeout=init_timeout)

            if worker.is_alive():
                logger.warning(
                    "EasyOCR initialization did not finish within %.0fs; OCR is unavailable "
                    "for this process. The background thread will not block shutdown.",
                    init_timeout,
                )
                self._easyocr_available = False
                return

            if outcome.get("reader") is not None:
                self._reader = outcome["reader"]
                self._easyocr_available = True
                logger.info("EasyOCR reader initialized.")
                return

            logger.warning(
                "EasyOCR model initialization failed: %s", outcome.get("error")
            )
            self._easyocr_available = False

    @property
    def adapter_name(self) -> str:
        return "Harshit-ClothingLabelOCR-Adapter"

    @property
    def is_available(self) -> bool:
        if self._custom_extractor is not None:
            return True
        self._ensure_reader()
        return self._easyocr_available or self._reader is not None

    def status_info(self) -> Dict[str, Any]:
        self._ensure_reader()
        status_label = (
            "REAL INTEGRATION VERIFIED"
            if self._easyocr_available
            else "CODE CONNECTED BUT NOT INFERENCE VERIFIED"
        )
        return {
            "adapter": self.adapter_name,
            "status": status_label,
            "engine": "EasyOCR + Regex Composition Parser",
            "supported_fibres": SUPPORTED_FIBRES,
            "easyocr_installed": self._easyocr_available,
        }

    def _sync_extract(self, image: ProcessedImage) -> OCRResult:
        """Synchronous CPU worker executing OpenCV preprocessing and OCR extraction."""
        self._ensure_reader()

        if self._custom_extractor is not None:
            return self._custom_extractor(image)

        # If EasyOCR is unavailable, return an unreadable result with transparent diagnostic warning
        if not self.is_available or self._reader is None:
            return OCRResult(
                composition=[],
                confidence=None,
                raw_text="",
                unreadable=True,
                warnings=[
                    "OCR engine (EasyOCR) is not available in the runtime environment. Label extraction skipped."
                ],
            )

        try:
            # 1. Convert ProcessedImage to numpy array for OpenCV preprocessing
            pil_img = image.to_pil()
            img_array = np.array(pil_img)

            # Convert RGB to BGR if needed by OpenCV
            if len(img_array.shape) == 3 and img_array.shape[2] == 3:
                try:
                    import cv2
                    img_bgr = cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR)
                except ImportError:
                    img_bgr = img_array
            else:
                img_bgr = img_array

            # 2. Apply Harshit's exact OpenCV enhancement pipeline
            enhanced_image = preprocess_image_array(img_bgr)

            # 3. Execute EasyOCR text detection
            results = self._reader.readtext(enhanced_image, detail=1, paragraph=False)

            # 4. Sort regions top-to-bottom, left-to-right (per Harshit's logic)
            results.sort(
                key=lambda item: (
                    min(point[1] for point in item[0]),
                    min(point[0] for point in item[0]),
                )
            )

            raw_text = " ".join(item[1] for item in results)
            confidences = [float(item[2]) for item in results if len(item) > 2]
            avg_confidence = float(np.mean(confidences)) if confidences else 0.0

            # 5. Parse textile composition using Harshit's regex
            parsed = self._parser(raw_text)

            composition_items: List[OCRCompositionItem] = []
            for fibre_name, percentages in parsed.items():
                # Use first detected percentage if multiple matches
                pct = percentages[0] if percentages else 0.0
                composition_items.append(
                    OCRCompositionItem(
                        material=fibre_name.title(),
                        percentage=float(pct),
                    )
                )

            unreadable = len(composition_items) == 0

            warnings = []
            if unreadable:
                warnings.append("No recognized textile composition percentages found on label.")

            return OCRResult(
                composition=composition_items,
                confidence=round(avg_confidence, 2) if avg_confidence > 0 else None,
                raw_text=raw_text,
                unreadable=unreadable,
                warnings=warnings,
            )

        except Exception as e:
            logger.exception("Error during OCR execution: %s", str(e))
            raise OCRProcessingError(
                message=f"OCR execution failed: {str(e)}",
                status_code=422,
            )

    async def extract_composition(
        self, image: ProcessedImage, **kwargs: Any
    ) -> OCRResult:
        """Asynchronously extract textile composition by offloading CPU inference to worker thread."""
        return await asyncio.to_thread(self._sync_extract, image)


# Global default OCR adapter instance
ocr_adapter = OCRAdapter()
