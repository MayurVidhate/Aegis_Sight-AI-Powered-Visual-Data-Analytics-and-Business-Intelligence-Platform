from __future__ import annotations

import threading
from dataclasses import dataclass, field
from pathlib import Path

from app.services.rules import Box, normalize


@dataclass
class ModelInfo:
    ready: bool
    model_path: str
    exists: bool
    class_names: list[str] = field(default_factory=list)
    message: str = ""
    error: str | None = None


class Detector:
    def status(self, model_path: str) -> ModelInfo:
        raise NotImplementedError

    def predict(self, image_bgr, model_path: str, confidence: float, iou: float) -> list[Box]:
        raise NotImplementedError


class YOLODetector(Detector):
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._loaded_path: str | None = None
        self._model = None
        self._names: list[str] = []

    def _load(self, model_path: str):
        path = Path(model_path)
        if not path.is_file():
            raise FileNotFoundError(
                f"No model file at {model_path}. Place a PPE-trained YOLO .pt file there "
                "or update Settings → Model path. A standard COCO YOLO model does not detect PPE."
            )
        if self._model is not None and self._loaded_path == str(path.resolve()):
            return self._model
        try:
            from ultralytics import YOLO
        except ImportError as exc:
            raise RuntimeError("Ultralytics is not installed. Run pip install -r requirements.txt.") from exc
        model = YOLO(str(path))
        names = model.names
        if isinstance(names, dict):
            self._names = [str(names[i]) for i in sorted(names.keys())]
        else:
            self._names = [str(item) for item in names]
        self._model = model
        self._loaded_path = str(path.resolve())
        return model

    def status(self, model_path: str) -> ModelInfo:
        path = Path(model_path)
        exists = path.is_file()
        if not exists:
            return ModelInfo(
                ready=False,
                model_path=str(path),
                exists=False,
                message=(
                    "PPE model file not found. Copy a PPE-trained Ultralytics YOLO weight to "
                    f"{path} or set a different path in Settings. "
                    "Do not use a generic COCO model unless it actually contains helmet/vest classes."
                ),
            )
        try:
            with self._lock:
                self._load(str(path))
            return ModelInfo(
                ready=True,
                model_path=str(path),
                exists=True,
                class_names=list(self._names),
                message=f"Loaded {path.name} with {len(self._names)} classes.",
            )
        except Exception as exc:  # noqa: BLE001 — surface load errors to the API
            return ModelInfo(
                ready=False,
                model_path=str(path),
                exists=True,
                message=f"Failed to load model: {exc}",
                error=str(exc),
            )

    def predict(self, image_bgr, model_path: str, confidence: float, iou: float) -> list[Box]:
        with self._lock:
            model = self._load(model_path)
            results = model.predict(
                source=image_bgr,
                conf=confidence,
                iou=iou,
                verbose=False,
            )
            names = self._names
        boxes: list[Box] = []
        if not results:
            return boxes
        result = results[0]
        if result.boxes is None:
            return boxes
        for box in result.boxes:
            xyxy = box.xyxy[0].tolist()
            cls_id = int(box.cls[0].item()) if box.cls is not None else -1
            conf = float(box.conf[0].item()) if box.conf is not None else 0.0
            if 0 <= cls_id < len(names):
                class_name = names[cls_id]
            else:
                class_name = str(cls_id)
            boxes.append(
                Box(
                    class_name=class_name,
                    confidence=conf,
                    x1=float(xyxy[0]),
                    y1=float(xyxy[1]),
                    x2=float(xyxy[2]),
                    y2=float(xyxy[3]),
                )
            )
        return boxes


def is_ppe_capable(class_names: list[str], alias_groups: list[list[str]]) -> tuple[bool, list[str], list[str]]:
    matched: list[str] = []
    missing: list[str] = []
    class_set = {normalize(name) for name in class_names}
    for group in alias_groups:
        if not group:
            continue
        key = group[0]
        if class_set & {normalize(item) for item in group}:
            matched.append(key)
        else:
            missing.append(key)
    return bool(matched), matched, missing
