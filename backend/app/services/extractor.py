from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class ExtractedItemDraft:
    category: str
    content: str
    source_passage: str
    page_number: int


CATEGORY_KEYWORDS = {
    "ppe_requirements": [
        "ppe",
        "helmet",
        "hard hat",
        "vest",
        "high-visibility",
        "hi-vis",
        "goggles",
        "safety glasses",
        "gloves",
        "boots",
        "ear protection",
        "respirator",
        "face shield",
        "protective equipment",
        "protective clothing",
    ],
    "safety_rules": [
        "mandatory",
        "prohibited",
        "must wear",
        "required to",
        "shall not",
        "safety policy",
        "speed limit",
        "no smoking",
        "strict adherence",
        "rule",
        "authorized personnel only",
    ],
    "workplace_hazards": [
        "hazard",
        "danger",
        "risk",
        "slippery",
        "toxic",
        "flammable",
        "combustible",
        "high voltage",
        "pinch point",
        "fall hazard",
        "falling objects",
        "sharp edge",
        "chemical spill",
    ],
    "inspection_findings": [
        "inspection",
        "audit finding",
        "observed",
        "inspector",
        "checklist",
        "non-conformity",
        "deficiency",
        "evaluated",
        "assessment",
        "condition found",
    ],
    "safety_violations": [
        "violation",
        "non-compliant",
        "breach",
        "infraction",
        "unauthorized",
        "bypassed",
        "unsecured",
        "missing guard",
        "failure to comply",
    ],
    "corrective_actions": [
        "corrective action",
        "remedy",
        "action required",
        "rectify",
        "repair immediately",
        "replace",
        "mitigation",
        "preventive measure",
        "follow-up",
    ],
    "emergency_procedures": [
        "emergency",
        "evacuation",
        "fire alarm",
        "assembly point",
        "first aid",
        "call 911",
        "eyewash station",
        "spill kit",
        "extinguisher",
        "shut-off valve",
    ],
    "equipment_safety": [
        "machinery",
        "crane",
        "forklift",
        "scaffold",
        "lockout",
        "tagout",
        "loto",
        "guardrail",
        "tool inspection",
        "maintenance",
        "operating instructions",
    ],
    "compliance_requirements": [
        "osha",
        "iso 45001",
        "regulatory",
        "standard",
        "statutory",
        "certification",
        "documentation",
        "safety training",
        "legal requirement",
    ],
}


def _split_into_sentences_or_clauses(text: str) -> list[str]:
    # Split on line breaks, bullet points, and periods
    raw_units = re.split(r"(?:\r?\n|•|\*|\d+\.|\.\s+)", text)
    cleaned = []
    for unit in raw_units:
        s = unit.strip()
        if len(s) >= 15:  # filter noise/tiny fragments
            cleaned.append(s)
    return cleaned


def extract_safety_items(pages: list[tuple[int, str]]) -> list[ExtractedItemDraft]:
    """
    Parses document pages and extracts categorized safety intelligence items.
    Each item is grounded strictly in a matching source passage with its exact page/row number.
    """
    results: list[ExtractedItemDraft] = []
    seen_passages: set[str] = set()

    for page_num, page_text in pages:
        if not page_text or len(page_text.strip()) < 10:
            continue

        units = _split_into_sentences_or_clauses(page_text)
        for unit in units:
            unit_lower = unit.lower()
            passage_key = (page_num, unit_lower[:80])
            if passage_key in seen_passages:
                continue

            matched_category = None
            for category, keywords in CATEGORY_KEYWORDS.items():
                if any(kw in unit_lower for kw in keywords):
                    matched_category = category
                    break

            if matched_category:
                seen_passages.add(passage_key)
                content = unit
                if len(content) > 300:
                    content = content[:297] + "..."

                results.append(
                    ExtractedItemDraft(
                        category=matched_category,
                        content=content,
                        source_passage=unit,
                        page_number=page_num,
                    )
                )

    return results
