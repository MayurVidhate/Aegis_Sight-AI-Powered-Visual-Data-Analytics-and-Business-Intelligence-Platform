from fastapi import Request

from app.services.detector import Detector, YOLODetector

_detector: Detector | None = None


def get_detector() -> Detector:
    global _detector
    if _detector is None:
        _detector = YOLODetector()
    return _detector


def set_detector(detector: Detector) -> None:
    global _detector
    _detector = detector


def detector_from_app(request: Request) -> Detector:
    return getattr(request.app.state, "detector", get_detector())
