
from __future__ import annotations

from typing import Any

# Passage ID format:
# (document filename, page number, chunk index)
PassageId = tuple[str, int, int]


BENCHMARK_DATASET: list[dict[str, Any]] = [
    {
        "question": "What PPE is required in Zone A?",
        "relevant_passages": [
            ("Aegis_Sight_Comprehensive_Workplace_Safety_Policy.pdf", 1, 1),
        ],
        "required_facts": [
            "certified safety helmet",
            "high-visibility vest",
            "protective safety shoes",
        ],
    },
    {
        "question": "What should workers do during a chemical spill?",
        "relevant_passages": [
            ("Aegis_Sight_Comprehensive_Workplace_Safety_Policy.pdf", 1, 4),
            ("Aegis_Sight_Comprehensive_Workplace_Safety_Policy.pdf", 1, 5),
            ("Aegis_Sight_Chemical_Handling_SOP.pdf", 1, 1),
        ],
        "required_facts": [
            "alert or warn nearby workers",
            "restrict access or isolate the area",
            "evacuate for large or dangerous spills",
            "contact the emergency response team",
        ],
    },
    {
        "question": "What PPE is mandatory when handling chemicals?",
        "relevant_passages": [
            ("Aegis_Sight_Chemical_Handling_SOP.pdf", 1, 0),
        ],
        "required_facts": [
            "chemical-resistant gloves",
            "splash goggles",
            "chemical-resistant apron",
            "closed-toe safety footwear",
        ],
    },
    {
        "question": "What is the emergency procedure during a fire or smoke alert?",
        "relevant_passages": [
            ("Aegis_Sight_Fire_Emergency_and_Evacuation_Plan.pdf", 1, 0),
            ("Aegis_Sight_Fire_Emergency_and_Evacuation_Plan.pdf", 1, 1),
        ],
        "required_facts": [
            "activate the nearest fire alarm",
            "use the nearest safe marked exit",
            "proceed to the outdoor assembly point",
            "report for roll call",
        ],
    },
    {
        "question": "What corrective action is required for finding INS-014?",
        "relevant_passages": [
            ("Aegis_Sight_Comprehensive_Workplace_Safety_Policy.pdf", 2, 8),
        ],
        "required_facts": [
            "stop scaffold use",
            "secure the access ladder",
            "competent person must reinspect",
            "record approval before reuse",
        ],
    },
    {
        "question": "What personal fall-arrest equipment is required for scaffold workers exposed to a fall hazard of 1.8 metres or more?",
        "relevant_passages": [
            ("Aegis_Sight_Comprehensive_Workplace_Safety_Policy.pdf", 1, 3),
        ],
        "required_facts": [
            "full-body harness",
            "approved anchorage",
            "compatible connectors",
            "lanyard or self-retracting lifeline",
        ],
    },
    {
        "question": "What are the forklift speed limits in pedestrian zones?",
        "relevant_passages": [
            ("Aegis_Sight_Forklift_Warehouse_Safety.pdf", 1, 1),
            ("Aegis_Sight_Comprehensive_Workplace_Safety_Policy.pdf", 1, 5),
        ],
        "required_facts": [
            "8 km/h inside the warehouse",
            "5 km/h at blind corners",
            "5 km/h at pedestrian crossings",
            "5 km/h at loading-bay entrances",
        ],
    },
    {
        "question": "How should a damaged hard hat be handled?",
        "relevant_passages": [
            ("Aegis_Sight_Comprehensive_Workplace_Safety_Policy.pdf", 2, 7),
            ("Aegis_Sight_Comprehensive_Workplace_Safety_Policy.pdf", 2, 8),
        ],
        "required_facts": [
            "remove damaged hard hat from service",
            "replace before work continues",
            "record replacements in the PPE register",
        ],
    },
    {
        "question": "What corrective action is required for a forklift with a damaged reversing alarm?",
        "relevant_passages": [
            ("Aegis_Sight_Forklift_Warehouse_Safety.pdf", 1, 2),
        ],
        "required_facts": [
            "remove forklift from service",
            "attach an out-of-service tag",
            "arrange repair before reuse",
        ],
    },
    {
        "question": "What should workers do if the east fire exit is blocked?",
        "relevant_passages": [
            ("Aegis_Sight_Fire_Emergency_and_Evacuation_Plan.pdf", 1, 2),
        ],
        "required_facts": [
            "remove the obstruction",
            "mark the route as no-storage",
            "verify during weekly inspections",
        ],
    },
    {
        "question": "What should workers do after chemical exposure to the skin or eyes?",
        "relevant_passages": [
            ("Aegis_Sight_Chemical_Handling_SOP.pdf", 1, 2),
        ],
        "required_facts": [
            "use emergency shower or eyewash immediately",
            "flush for at least 15 minutes unless the SDS specifies otherwise",
            "obtain medical evaluation",
        ],
    },
]


def precision_at_k(
    retrieved: list[PassageId],
    relevant: set[PassageId],
    k: int,
) -> float:
    """Calculate Precision@K using a fixed K denominator."""
    if k < 1:
        raise ValueError("k must be at least 1")

    top_k = retrieved[:k]
    relevant_count = sum(item in relevant for item in top_k)

    return relevant_count / k


def recall_at_k(
    retrieved: list[PassageId],
    relevant: set[PassageId],
    k: int,
) -> float:
    """Calculate Recall@K against all known relevant passages."""
    if k < 1:
        raise ValueError("k must be at least 1")

    if not relevant:
        return 0.0

    top_k = retrieved[:k]
    relevant_count = sum(item in relevant for item in top_k)

    return relevant_count / len(relevant)


def reciprocal_rank(
    retrieved: list[PassageId],
    relevant: set[PassageId],
) -> float:
    """Calculate reciprocal rank of the first relevant passage."""
    for rank, item in enumerate(retrieved, start=1):
        if item in relevant:
            return 1.0 / rank

    return 0.0


def hit_rate_at_k(
    retrieved: list[PassageId],
    relevant: set[PassageId],
    k: int,
) -> float:
    """Return 1 if at least one relevant passage occurs in top K."""
    if k < 1:
        raise ValueError("k must be at least 1")

    return float(any(item in relevant for item in retrieved[:k]))


def evaluate_retrieval(
    retrieved: list[PassageId],
    relevant: set[PassageId],
    k: int = 3,
) -> dict[str, float]:
    """Calculate all retrieval metrics for one benchmark question."""
    return {
        "precision_at_k": round(
            precision_at_k(retrieved, relevant, k), 4
        ),
        "recall_at_k": round(
            recall_at_k(retrieved, relevant, k), 4
        ),
        "reciprocal_rank": round(
            reciprocal_rank(retrieved, relevant), 4
        ),
        "hit_rate_at_k": round(
            hit_rate_at_k(retrieved, relevant, k), 4
        ),
    }
