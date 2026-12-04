
from __future__ import annotations

import re
from typing import Any


INSUFFICIENT_EVIDENCE = (
    "No supporting information found in the uploaded documents."
)


# Alternative phrases are used to recognize reasonable wording variations.
# These patterns are evaluation rules, not additional safety requirements.
FACT_ALIASES: dict[str, tuple[str, ...]] = {
    "certified safety helmet": ("certified safety helmet", "certified helmet"),
    "high-visibility vest": ("high-visibility vest", "high visibility vest"),
    "protective safety shoes": ("protective safety shoes", "safety shoes"),

    "alert or warn nearby workers": (
        "alert nearby workers", "warn nearby workers",
        "warn other workers", "alert nearby personnel",
    ),
    "restrict access or isolate the area": (
        "restrict access", "isolate the area", "isolate the spill area",
    ),
    "evacuate for large or dangerous spills": (
    "evacuate the area",
    "evacuate workers",
    "evacuate the site",
    "evacuate for a large spill",
    "for a large spill unknown substance strong vapour or injury evacuate",
    "evacuate by the designated route",
    ),
    "contact the emergency response team": (
        "contact the emergency response team",
        "notify the emergency response team",
    ),

    "chemical-resistant gloves": ("chemical-resistant gloves", "chemical resistant gloves"),
    "splash goggles": ("splash goggles",),
    "chemical-resistant apron": ("chemical-resistant apron", "chemical resistant apron"),
    "closed-toe safety footwear": ("closed-toe safety footwear", "closed toe safety footwear"),

    "activate the nearest fire alarm": (
        "activate the nearest fire alarm", "raise the alarm",
        "activate the fire alarm",
    ),
    "use the nearest safe marked exit": (
        "nearest safe marked exit", "nearest safe exit", "safe marked exit",
    ),
    "proceed to the outdoor assembly point": (
        "outdoor assembly point", "assembly point",
    ),
    "report for roll call": ("report for roll call", "roll call"),

    "stop scaffold use": ("stop scaffold use", "stop using the scaffold"),
    "secure the access ladder": ("secure the access ladder", "secure the ladder"),
    "competent person must reinspect": (
        "competent person must reinspect",
        "competent person must re-inspect",
        "reinspect the scaffold",
        "re-inspect the scaffold",
    ),
    "record approval before reuse": (
        "record approval before reuse", "record approval before reusing",
        "approval before reuse",
    ),

    "full-body harness": ("full-body harness", "full body harness"),
    "approved anchorage": ("approved anchorage", "approved anchor point"),
    "compatible connectors": ("compatible connectors",),
    "lanyard or self-retracting lifeline": (
        "lanyard", "self-retracting lifeline", "self retracting lifeline",
    ),

    "8 km/h inside the warehouse": (
    "8 km/h inside the warehouse",
    "8 km/h in the warehouse",
    "maximum forklift speed inside the warehouse is 8 km/h",
    ),
    "5 km/h at blind corners": ("5 km/h at blind corners",),
    "5 km/h at pedestrian crossings": (
    "5 km/h at pedestrian crossings",
    "5 km/h at blind corners pedestrian crossings",
    ),
    "5 km/h at loading-bay entrances": (
    "5 km/h at loading-bay entrances",
    "5 km/h at loading bay entrances",
    "5 km/h at blind corners pedestrian crossings and loading bay entrances",
    ),

    "remove damaged hard hat from service": (
        "remove damaged hard hat from service",
        "remove a damaged hard hat from service",
        "remove the damaged hard hat",
        "damaged hard hat must be removed",
    ),
    "replace before work continues": (
        "replace before work continues",
        "replace it before work continues",
        "replacement before work continues",
    ),
    "record replacements in the PPE register": (
        "record replacements in the ppe register",
        "record the replacement in the ppe register",
        "ppe register",
    ),

    "remove forklift from service": (
    "remove forklift from service",
    "remove the forklift from service",
    "remove it from service",
    ),
    "attach an out-of-service tag": (
        "out-of-service tag", "out of service tag",
    ),
    "arrange repair before reuse": (
        "arrange repair before reuse",
        "repair before reuse",
        "repair before using again",
    ),

    "remove the obstruction": (
        "remove the obstruction", "clear the obstruction",
    ),
    "mark the route as no-storage": (
        "mark the route as no-storage",
        "mark the route as no storage",
        "no-storage",
    ),
    "verify during weekly inspections": (
        "verify during weekly inspections",
        "check during weekly inspections",
        "weekly inspections",
    ),

    "use emergency shower or eyewash immediately": (
        "emergency shower", "eyewash immediately",
        "emergency eyewash",
    ),
    "flush for at least 15 minutes unless the SDS specifies otherwise": (
        "flush for at least 15 minutes",
        "flush for 15 minutes",
        "at least 15 minutes",
    ),
    "obtain medical evaluation": (
        "obtain medical evaluation",
        "seek medical evaluation",
        "medical evaluation",
    ),
}


def _normalize(text: str) -> str:
    """Normalize text for consistent phrase matching."""
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _fact_is_present(text: str, fact: str) -> bool:
    """Check whether a required fact or one of its aliases occurs in text."""
    normalized_text = f" {_normalize(text)} "

    aliases = FACT_ALIASES.get(fact, (fact,))

    return any(
        f" {_normalize(alias)} " in normalized_text
        for alias in aliases
    )


def evaluate_answer_quality(
    question: str,
    answer: str,
    retrieved_passages: list[dict[str, Any]],
    required_facts: list[str],
    citation_valid: bool | None = None,
    citation_present: bool | None = None,
) -> dict[str, Any]:
    """
    Evaluate one generated answer using transparent rule-based metrics.

    This evaluator does not call an LLM or modify any database.
    """

    answer = (answer or "").strip()

    evidence_text = " ".join(
        str(passage.get("passage", passage.get("text", "")))
        for passage in retrieved_passages
    )

    answer_facts = [
        fact for fact in required_facts
        if _fact_is_present(answer, fact)
    ]

    evidence_facts = [
        fact for fact in required_facts
        if _fact_is_present(evidence_text, fact)
    ]

    grounded_facts = [
        fact for fact in answer_facts
        if fact in evidence_facts
    ]

    missing_facts = [
        fact for fact in required_facts
        if fact not in answer_facts
    ]

    unsupported_answer_facts = [
        fact for fact in answer_facts
        if fact not in evidence_facts
    ]

    total_facts = len(required_facts)

    fact_coverage = (
        len(answer_facts) / total_facts
        if total_facts else 1.0
    )

    evidence_coverage = (
        len(evidence_facts) / total_facts
        if total_facts else 1.0
    )

    grounding_coverage = (
        len(grounded_facts) / total_facts
        if total_facts else 1.0
    )

    # Token overlap is a simple relevance proxy, not semantic judgment.
    stop_words = {
        "what", "which", "when", "where", "why", "how",
        "is", "are", "the", "a", "an", "and", "or",
        "to", "of", "in", "for", "on", "with", "do",
        "does", "must", "should", "can", "be",
    }

    question_words = {
        word for word in _normalize(question).split()
        if word not in stop_words
    }

    answer_words = set(_normalize(answer).split())

    relevance_score = (
        len(question_words.intersection(answer_words))
        / len(question_words)
        if question_words else 0.0
    )

    is_insufficient = (
        _normalize(answer) == _normalize(INSUFFICIENT_EVIDENCE)
    )

    return {
        "question": question,
        "answer": answer,
        "required_fact_count": total_facts,
        "answer_fact_count": len(answer_facts),
        "evidence_fact_count": len(evidence_facts),
        "grounded_fact_count": len(grounded_facts),
        "fact_coverage": round(fact_coverage, 4),
        "evidence_coverage": round(evidence_coverage, 4),
        "grounding_coverage": round(grounding_coverage, 4),
        "relevance_score": round(relevance_score, 4),
        "citation_valid": citation_valid,
        "citation_present": citation_present,
        "insufficient_evidence": is_insufficient,
        "matched_facts": answer_facts,
        "grounded_facts": grounded_facts,
        "missing_facts": missing_facts,
        "unsupported_answer_facts": unsupported_answer_facts,
    }


def summarize_answer_quality(
    results: list[dict[str, Any]],
) -> dict[str, Any]:
    """Calculate mean answer-quality metrics across benchmark questions."""

    if not results:
        raise ValueError("No answer-quality results supplied")

    metric_names = (
        "fact_coverage",
        "evidence_coverage",
        "grounding_coverage",
        "relevance_score",
    )

    summary = {
        f"mean_{name}": round(
            sum(result[name] for result in results) / len(results),
            4,
        )
        for name in metric_names
    }

    citation_results = [
        result["citation_valid"]
        for result in results
        if result["citation_valid"] is not None
    ]

    summary["citation_validity_rate"] = (
        round(
            sum(citation_results) / len(citation_results),
            4,
        )
        if citation_results else None
    )

    citation_presence_results = [
        result["citation_present"]
        for result in results
        if result.get("citation_present") is not None
    ]

    summary["citation_presence_rate"] = (
        round(
            sum(citation_presence_results) / len(citation_presence_results),
            4,
        )
        if citation_presence_results else None
    )

    summary["total_questions"] = len(results)

    summary["insufficient_evidence_count"] = sum(
        result["insufficient_evidence"]
        for result in results
    )

    return summary
