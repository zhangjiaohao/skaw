from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from .router_client import RouterClient

YOLO_MODEL_PATH = Path("/root/autodl-tmp/models/yolo26m/best.pt")
SAM3_MODEL_PATH = Path("/root/autodl-tmp/models/y_sam3/sam3.pt")


@dataclass
class ModelPool:
    yolo_model_path: Path = YOLO_MODEL_PATH
    sam3_model_path: Path = SAM3_MODEL_PATH
    _yolo: Optional[Any] = None
    _sam3_predictor: Optional[Any] = None
    _router_client: Optional[RouterClient] = None

    @property
    def yolo(self) -> Any:
        if self._yolo is None:
            if not self.yolo_model_path.exists():
                raise FileNotFoundError(f"YOLO model not found: {self.yolo_model_path}")
            from ultralytics import YOLO

            self._yolo = YOLO(str(self.yolo_model_path))
        return self._yolo

    @property
    def sam3_predictor(self) -> Any:
        if self._sam3_predictor is None:
            if not self.sam3_model_path.exists():
                raise FileNotFoundError(f"SAM3 model not found: {self.sam3_model_path}")
            import torch
            from ultralytics.models.sam import SAM3SemanticPredictor

            overrides = {
                "conf": 0.3,
                "task": "segment",
                "mode": "predict",
                "model": str(self.sam3_model_path),
                "half": torch.cuda.is_available(),
                "save": False,
                "verbose": False,
            }
            self._sam3_predictor = SAM3SemanticPredictor(overrides=overrides)
        return self._sam3_predictor

    @property
    def router_client(self) -> RouterClient:
        if self._router_client is None:
            self._router_client = RouterClient()
        return self._router_client


DEFAULT_MODEL_POOL = ModelPool()
