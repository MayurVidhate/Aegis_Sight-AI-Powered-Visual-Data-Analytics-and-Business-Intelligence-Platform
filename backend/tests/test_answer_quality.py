
import pytest

from app.services.agent.answer_quality import (
    INSUFFICIENT_EVIDENCE,
    evaluate_answer_quality,
    summarize_answer_quality,
)


def test_complete_grounded_answer():
    question = "What PPE is required in Zone A?"

    answer = (
        "Workers entering Zone A must wear a certified safety helmet, "
        "high-visibility vest and protective safety shoes."
    )

    passages = [
        {
            "passage": (
                "All workers entering Zone A must wear a certified "
                "safety helmet, high-visibility vest and protective "
                "safety shoes."
            )
        }
    ]

    facts = [
        "certified safety helmet",
        "high-visibility vest",
        "protective safety shoes",
    ]

    result = evaluate_answer_quality(
        question, answer, passages, facts
    )

    assert result["fact_coverage"] == 1.0
    assert result["evidence_coverage"] == 1.0
    assert result["grounding_coverage"] == 1.0
    assert result["missing_facts"] == []
    assert result["unsupported_answer_facts"] == []


def test_missing_required_fact():
    question = "What PPE is required in Zone A?"

    answer = "Workers must wear a certified safety helmet."

    passages = [
        {
            "passage": (
                "Zone A requires a certified safety helmet, "
                "high-visibility vest and protective safety shoes."
            )
        }
    ]

    facts = [
        "certified safety helmet",
        "high-visibility vest",
        "protective safety shoes",
    ]

    result = evaluate_answer_quality(
        question, answer, passages, facts
    )

    assert result["fact_coverage"] == 0.3333
    assert result["missing_facts"] == [
        "high-visibility vest",
        "protective safety shoes",
    ]


def test_unsupported_answer_fact():
    question = "What PPE is required in Zone A?"

    answer = (
        "Workers must wear a certified safety helmet, "
        "high-visibility vest and protective safety shoes."
    )

    passages = [
        {
            "passage": (
                "Workers must wear a certified safety helmet "
                "and high-visibility vest."
            )
        }
    ]

    facts = [
        "certified safety helmet",
        "high-visibility vest",
        "protective safety shoes",
    ]

    result = evaluate_answer_quality(
        question, answer, passages, facts
    )

    assert result["fact_coverage"] == 1.0
    assert result["grounded_fact_count"] == 2
    assert result["grounding_coverage"] == 0.6667
    assert result["unsupported_answer_facts"] == [
        "protective safety shoes"
    ]


def test_insufficient_evidence_detection():
    result = evaluate_answer_quality(
        question="What is the company password policy?",
        answer=INSUFFICIENT_EVIDENCE,
        retrieved_passages=[],
        required_facts=[],
    )

    assert result["insufficient_evidence"] is True
    assert result["fact_coverage"] == 1.0
    assert result["grounding_coverage"] == 1.0


def test_citation_metrics_are_preserved():
    result = evaluate_answer_quality(
        question="What PPE is required?",
        answer="Wear a certified safety helmet.",
        retrieved_passages=[],
        required_facts=["certified safety helmet"],
        citation_valid=False,
        citation_present=True,
    )

    assert result["citation_valid"] is False
    assert result["citation_present"] is True


def test_missing_citation_is_not_evaluated():
    result = evaluate_answer_quality(
        question="What PPE is required?",
        answer="Wear a certified safety helmet.",
        retrieved_passages=[],
        required_facts=["certified safety helmet"],
        citation_valid=None,
        citation_present=False,
    )

    assert result["citation_valid"] is None
    assert result["citation_present"] is False


def test_summary_calculates_average_metrics():
    results = [
        {
            "fact_coverage": 1.0,
            "evidence_coverage": 1.0,
            "grounding_coverage": 1.0,
            "relevance_score": 0.8,
            "citation_valid": True,
            "citation_present": True,
            "insufficient_evidence": False,
        },
        {
            "fact_coverage": 0.5,
            "evidence_coverage": 1.0,
            "grounding_coverage": 0.5,
            "relevance_score": 0.6,
            "citation_valid": False,
            "citation_present": False,
            "insufficient_evidence": False,
        },
    ]

    summary = summarize_answer_quality(results)

    assert summary["total_questions"] == 2
    assert summary["mean_fact_coverage"] == 0.75
    assert summary["mean_evidence_coverage"] == 1.0
    assert summary["mean_grounding_coverage"] == 0.75
    assert summary["mean_relevance_score"] == 0.7
    assert summary["citation_validity_rate"] == 0.5
    assert summary["citation_presence_rate"] == 0.5


def test_empty_summary_is_rejected():
    with pytest.raises(ValueError):
        summarize_answer_quality([])
