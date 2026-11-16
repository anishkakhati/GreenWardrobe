"""Demo Computer Vision Adapter for Anshika Thakur's 8-Class ResNet-18 Model.

Wraps demo_initialized.pth (8 classes: Leather, Wool, Cotton, Polyester,
Camel, Nylon, Silk, Fur) as a separate, distinct inference path from the
33-class TextileNet production VisionAdapter.
"""

import ast
import asyncio
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from app.core.exceptions import VisionProcessingError
from app.core.logging import logger
from app.integrations.base import BaseVisionAdapter
from app.schemas.response import VisionPrediction
from app.services.image_service import ProcessedImage


class DemoVisionAdapter(BaseVisionAdapter):
    """Adapter wrapping the 8-class demo ResNet-18 material predictor."""

    def __init__(
        self,
        checkpoint_path: Optional[Path] = None,
        labels_path: Optional[Path] = None,
        confidence_threshold: float = 0.55,
    ):
        project_root = Path(__file__).resolve().parents[3]
        self._checkpoint_path = checkpoint_path or (
            project_root / "computer-vision" / "checkpoints" / "demo_initialized.pth"
        )
        self._labels_path = labels_path or (
            project_root / "computer-vision" / "data" / "demo" / "demo_labels.txt"
        )
        self._confidence_threshold = confidence_threshold
        self._model = None
        self._id_to_class: Dict[int, str] = {}
        self._initialized = False

    def _load_label_mapping(self) -> None:
        """Load 8 demo class labels."""
        if self._labels_path.exists():
            try:
                with self._labels_path.open() as f:
                    class_to_id = ast.literal_eval(f.read())
                self._id_to_class = {v: k for k, v in class_to_id.items()}
            except Exception as e:
                logger.error("Failed to parse demo_labels.txt: %s", e)

    def _ensure_model(self) -> None:
        """Lazy-load 8-class ResNet-18 PyTorch model."""
        if self._initialized:
            return

        try:
            import torch
            self._load_label_mapping()

            if not self._checkpoint_path.exists() or not self._id_to_class:
                logger.warning(
                    "Demo checkpoint not found at '%s'. Demo vision adapter unavailable.",
                    self._checkpoint_path,
                )
                self._model = None
            else:
                from app.integrations.teammate_modules.vision.resnet import get_resnet18
                logger.info("Loading 8-class demo ResNet-18 checkpoint from %s", self._checkpoint_path)
                ckpt = torch.load(self._checkpoint_path, map_location="cpu", weights_only=True)
                num_classes = ckpt.get("num_classes", len(self._id_to_class))
                model = get_resnet18(num_classes=num_classes)
                state_dict = ckpt.get("model_state_dict", ckpt.get("model", ckpt))
                model.load_state_dict(state_dict, strict=True)
                model.eval()
                self._model = model
        except Exception as e:
            logger.warning("Failed to load demo ResNet-18 model: %s", str(e))
            self._model = None
        finally:
            self._initialized = True

    @property
    def adapter_name(self) -> str:
        return "Anshika-ResNet18-Demo-8Class-Adapter"

    @property
    def is_available(self) -> bool:
        self._ensure_model()
        return self._model is not None

    def status_info(self) -> Dict[str, Any]:
        checkpoint_exists = self._checkpoint_path.is_file()
        model_loaded = self._model is not None

        return {
            "adapter": self.adapter_name,
            "status": "OPERATIONAL" if model_loaded else "CHECKPOINT_MISSING",
            "architecture": "ResNet-18 (8-class demo)",
            "supported_classes": list(self._id_to_class.values()),
            "checkpoint_configured": str(self._checkpoint_path),
            "checkpoint_exists": checkpoint_exists,
            "model_loaded": model_loaded,
        }

    def _sync_predict(self, image: ProcessedImage) -> VisionPrediction:
        self._ensure_model()

        if not self.is_available or self._model is None:
            return VisionPrediction(
                predicted_material=None,
                confidence=None,
                alternatives=[],
                warnings=[
                    f"Demo vision model checkpoint not found at '{self._checkpoint_path}'. "
                    "Run 'git lfs fetch' to retrieve demo_initialized.pth."
                ],
            )

        try:
            import torch
            from PIL import Image

            pil_image = image.to_rgb_pil().resize((224, 224))
            array = np.asarray(pil_image, dtype=np.float32) / 255.0
            tensor = torch.from_numpy(array).permute(2, 0, 1).unsqueeze(0)

            with torch.inference_mode():
                outputs = self._model(tensor)
                probabilities = torch.softmax(outputs, dim=1)[0]
                topk = torch.topk(probabilities, k=min(3, len(self._id_to_class)))

            top_indices = topk.indices.cpu().numpy()
            top_probs = topk.values.cpu().numpy()

            primary_idx = int(top_indices[0])
            primary_class = self._id_to_class.get(primary_idx, "Unknown")
            primary_conf = float(top_probs[0])

            alternatives: List[str] = [
                self._id_to_class[int(idx)]
                for idx in top_indices[1:]
                if int(idx) in self._id_to_class
            ]

            prob_dict: Dict[str, float] = {
                self._id_to_class[int(idx)]: round(float(prob), 4)
                for idx, prob in zip(top_indices, top_probs)
                if int(idx) in self._id_to_class
            }

            return VisionPrediction(
                predicted_material=primary_class,
                confidence=round(primary_conf, 2),
                alternatives=alternatives,
                probabilities=prob_dict,
                warnings=[
                    "Analysis generated using 8-class demo visual predictor (Leather, Wool, Cotton, Polyester, Camel, Nylon, Silk, Fur). Production 33-class TextileNet checkpoint (res18_ckpt.pth) pending asset deployment."
                ],
            )

        except Exception as e:
            logger.exception("Error during demo Computer Vision inference: %s", str(e))
            raise VisionProcessingError(
                message=f"Demo vision model inference failed: {str(e)}",
                status_code=422,
            )

    async def predict_material(
        self, image: ProcessedImage, **kwargs: Any
    ) -> VisionPrediction:
        return await asyncio.to_thread(self._sync_predict, image)


# Global default demo vision adapter instance
demo_vision_adapter = DemoVisionAdapter()
