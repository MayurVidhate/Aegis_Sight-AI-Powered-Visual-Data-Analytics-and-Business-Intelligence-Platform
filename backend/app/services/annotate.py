from __future__ import annotations

import cv2
import numpy as np

from app.services.rules import Box, ViolationDraft, normalize

CLASS_COLORS = {
    "person": (214, 211, 80),
    "worker": (214, 211, 80),
    "helmet": (80, 200, 160),
    "hardhat": (80, 200, 160),
    "vest": (90, 190, 90),
    "safety_vest": (90, 190, 90),
}
DEFAULT_COLOR = (180, 180, 40)
VIOLATION_COLOR = (60, 90, 220)


def _color_for(class_name: str) -> tuple[int, int, int]:
    return CLASS_COLORS.get(normalize(class_name), DEFAULT_COLOR)


def annotate_frame(image_bgr: np.ndarray, boxes: list[Box], drafts: list[ViolationDraft]) -> np.ndarray:
    canvas = image_bgr.copy()
    for box in boxes:
        color = _color_for(box.class_name)
        pt1 = (int(box.x1), int(box.y1))
        pt2 = (int(box.x2), int(box.y2))
        cv2.rectangle(canvas, pt1, pt2, color, 2)
        label = f"{box.class_name} {box.confidence:.2f}"
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv2.rectangle(canvas, (pt1[0], max(0, pt1[1] - th - 8)), (pt1[0] + tw + 6, pt1[1]), color, -1)
        cv2.putText(
            canvas,
            label,
            (pt1[0] + 3, pt1[1] - 4),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (12, 16, 24),
            1,
            cv2.LINE_AA,
        )
    for draft in drafts:
        if draft.person_box is None or draft.status not in {"potential_violation", "needs_review"}:
            continue
        box = draft.person_box
        pt1 = (int(box.x1), int(box.y1))
        pt2 = (int(box.x2), int(box.y2))
        cv2.rectangle(canvas, pt1, pt2, VIOLATION_COLOR, 3)
        tag = f"{draft.status}: {draft.rule_name}"
        cv2.putText(
            canvas,
            tag,
            (pt1[0], min(canvas.shape[0] - 8, pt2[1] + 18)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            VIOLATION_COLOR,
            1,
            cv2.LINE_AA,
        )
    return canvas
