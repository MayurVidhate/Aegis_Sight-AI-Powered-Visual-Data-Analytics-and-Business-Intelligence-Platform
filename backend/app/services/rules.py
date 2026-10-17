from __future__ import annotations

import json
from dataclasses import dataclass

from app.models import SafetyRule


def normalize(name: str) -> str:
    return "".join(ch for ch in name.lower().replace("-", "_") if ch.isalnum() or ch == "_")


def parse_aliases(raw: str) -> list[str]:
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return [str(item) for item in data]
    except (json.JSONDecodeError, TypeError):
        pass
    return [part.strip() for part in raw.split(",") if part.strip()]


@dataclass
class Box:
    class_name: str
    confidence: float
    x1: float
    y1: float
    x2: float
    y2: float
    frame_index: int = 0
    timestamp_ms: int = 0

    @property
    def cx(self) -> float:
        return (self.x1 + self.x2) / 2

    @property
    def cy(self) -> float:
        return (self.y1 + self.y2) / 2

    @property
    def width(self) -> float:
        return max(1.0, self.x2 - self.x1)

    @property
    def height(self) -> float:
        return max(1.0, self.y2 - self.y1)


@dataclass
class ViolationDraft:
    rule_id: int | None
    rule_name: str
    rule_key: str
    status: str
    reason: str
    frame_index: int
    timestamp_ms: int
    person_box: Box | None = None


def model_supports_aliases(model_classes: list[str], aliases: list[str]) -> bool:
    class_set = {normalize(name) for name in model_classes}
    alias_set = {normalize(name) for name in aliases}
    return bool(class_set & alias_set)


def expand_person_region(person: Box, rule_key: str) -> tuple[float, float, float, float]:
    pad_x = 0.18 * person.width
    pad_y = 0.12 * person.height
    x1, y1, x2, y2 = person.x1 - pad_x, person.y1 - pad_y, person.x2 + pad_x, person.y2 + pad_y
    key = normalize(rule_key)
    if key in {"helmet", "hardhat", "goggles", "mask"}:
        y1 -= 0.4 * person.height
    if key in {"boots"}:
        y1 = person.y1 + 0.55 * person.height
        y2 = person.y2 + 0.15 * person.height
    return x1, y1, x2, y2


def point_in_box(px: float, py: float, region: tuple[float, float, float, float]) -> bool:
    x1, y1, x2, y2 = region
    return x1 <= px <= x2 and y1 <= py <= y2


def associated_ppe(person: Box, ppe_boxes: list[Box], rule_key: str) -> list[Box]:
    region = expand_person_region(person, rule_key)
    return [box for box in ppe_boxes if point_in_box(box.cx, box.cy, region)]


def boxes_matching(boxes: list[Box], aliases: list[str]) -> list[Box]:
    alias_set = {normalize(name) for name in aliases}
    return [box for box in boxes if normalize(box.class_name) in alias_set]


def evaluate_frame(
    boxes: list[Box],
    rules: list[SafetyRule],
    model_classes: list[str],
    frame_index: int = 0,
    timestamp_ms: int = 0,
) -> list[ViolationDraft]:
    drafts: list[ViolationDraft] = []
    for rule in rules:
        if not rule.enabled:
            continue
        aliases = parse_aliases(rule.class_aliases)
        person_aliases = parse_aliases(rule.person_aliases)
        persons = boxes_matching(boxes, person_aliases)

        if not model_supports_aliases(model_classes, aliases):
            drafts.append(
                ViolationDraft(
                    rule_id=rule.id,
                    rule_name=rule.name,
                    rule_key=rule.rule_key,
                    status="needs_review",
                    reason=(
                        f"The configured model does not include a class for '{rule.name}'. "
                        f"Expected one of: {', '.join(aliases)}. "
                        "Configure a PPE-trained model or update class aliases in Settings."
                    ),
                    frame_index=frame_index,
                    timestamp_ms=timestamp_ms,
                )
            )
            continue

        if not persons:
            drafts.append(
                ViolationDraft(
                    rule_id=rule.id,
                    rule_name=rule.name,
                    rule_key=rule.rule_key,
                    status="needs_review",
                    reason=(
                        f"No worker/person was detected on this frame, so '{rule.name}' "
                        "cannot be evaluated automatically and needs human review."
                    ),
                    frame_index=frame_index,
                    timestamp_ms=timestamp_ms,
                )
            )
            continue

        ppe_boxes = boxes_matching(boxes, aliases)
        for person in persons:
            matches = associated_ppe(person, ppe_boxes, rule.rule_key)
            if matches:
                continue
            drafts.append(
                ViolationDraft(
                    rule_id=rule.id,
                    rule_name=rule.name,
                    rule_key=rule.rule_key,
                    status="potential_violation",
                    reason=(
                        f"A person was detected without associated '{rule.name}' "
                        f"(class aliases: {', '.join(aliases)}). Confirm or clear after review."
                    ),
                    frame_index=frame_index,
                    timestamp_ms=timestamp_ms,
                    person_box=person,
                )
            )
    return drafts



DEFAULT_RULES: list[dict] = [
    {
        "name": "Helmet required",
        "rule_key": "helmet",
        "description": "Each detected person should have an associated helmet or hard hat.",
        "class_aliases": [
            "helmet", "hardhat", "hard_hat", "safety_helmet",
            "head_protection", "hat"
        ],
        "person_aliases": ["person", "worker", "pedestrian", "human"],
        "enabled": True,
        "severity": "high",
    },
    {
        "name": "Safety vest required",
        "rule_key": "vest",
        "description": "Each detected person should have an associated safety vest.",
        "class_aliases": [
            "vest", "safety_vest", "hi_vis", "high_vis",
            "highvis", "reflective_vest", "jacket"
        ],
        "person_aliases": ["person", "worker", "pedestrian", "human"],
        "enabled": True,
        "severity": "high",
    },
    {
        "name": "Safety goggles required",
        "rule_key": "goggles",
        "description": "Each detected person should have associated safety goggles.",
        "class_aliases": [
            "goggles", "safety_goggles", "glasses",
            "safety_glasses", "eye_protection"
        ],
        "person_aliases": ["person", "worker", "pedestrian", "human"],
        "enabled": False,
        "severity": "medium",
    },
    {
        "name": "Hand gloves required",
        "rule_key": "gloves",
        "description": "Each detected person should have associated protective hand gloves.",
        "class_aliases": [
            "gloves", "glove", "hand_gloves",
            "safety_gloves", "protective_gloves"
        ],
        "person_aliases": ["person", "worker", "pedestrian", "human"],
        "enabled": False,
        "severity": "medium",
    },
]
