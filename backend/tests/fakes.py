from __future__ import annotations

from app.services.detector import Detector, ModelInfo
from app.services.rules import Box


class FakeDetector(Detector):
    def __init__(self, class_names: list[str] | None = None, boxes: list[Box] | None = None) -> None:
        self.class_names = class_names or ["person", "helmet", "vest"]
        self.boxes = boxes if boxes is not None else []
        self.ready = True
        self.exists = True
        self.message = "Fake PPE detector"

    def status(self, model_path: str) -> ModelInfo:
        return ModelInfo(
            ready=self.ready,
            model_path=model_path,
            exists=self.exists,
            class_names=self.class_names,
            message=self.message,
        )

    def predict(self, image_bgr, model_path: str, confidence: float, iou: float) -> list[Box]:
        return list(self.boxes)
