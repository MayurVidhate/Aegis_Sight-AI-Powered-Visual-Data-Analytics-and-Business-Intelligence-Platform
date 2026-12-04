
import pytest

from app.services.agent.benchmark_dataset import (
    BENCHMARK_DATASET,
    evaluate_retrieval,
    hit_rate_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)


DOC = "Aegis_Sight_Comprehensive_Workplace_Safety_Policy.pdf"

RELEVANT_1 = (DOC, 1, 1)
RELEVANT_2 = (DOC, 1, 4)
IRRELEVANT = (DOC, 1, 0)


def test_benchmark_dataset_contains_eleven_questions():
    assert len(BENCHMARK_DATASET) == 11


def test_every_question_has_ground_truth():
    for item in BENCHMARK_DATASET:
        assert item["question"].strip()
        assert item["relevant_passages"]
        assert item["required_facts"]


def test_precision_at_k():
    retrieved = [RELEVANT_1, IRRELEVANT, RELEVANT_2]
    relevant = {RELEVANT_1, RELEVANT_2}

    assert precision_at_k(retrieved, relevant, 3) == pytest.approx(2 / 3)


def test_recall_at_k():
    retrieved = [RELEVANT_1, IRRELEVANT]
    relevant = {RELEVANT_1, RELEVANT_2}

    assert recall_at_k(retrieved, relevant, 2) == pytest.approx(0.5)


def test_reciprocal_rank():
    retrieved = [IRRELEVANT, RELEVANT_1, RELEVANT_2]
    relevant = {RELEVANT_1, RELEVANT_2}

    assert reciprocal_rank(retrieved, relevant) == pytest.approx(0.5)


def test_reciprocal_rank_returns_zero_when_no_match():
    assert reciprocal_rank([IRRELEVANT], {RELEVANT_1}) == 0.0


def test_hit_rate_at_k():
    assert hit_rate_at_k([IRRELEVANT, RELEVANT_1], {RELEVANT_1}, 2) == 1.0
    assert hit_rate_at_k([IRRELEVANT], {RELEVANT_1}, 1) == 0.0


def test_evaluate_retrieval_returns_all_metrics():
    result = evaluate_retrieval(
        [RELEVANT_1, IRRELEVANT, RELEVANT_2],
        {RELEVANT_1, RELEVANT_2},
        k=3,
    )

    assert result == {
        "precision_at_k": 0.6667,
        "recall_at_k": 1.0,
        "reciprocal_rank": 1.0,
        "hit_rate_at_k": 1.0,
    }


@pytest.mark.parametrize(
    "metric",
    [
        lambda: precision_at_k([], set(), 0),
        lambda: recall_at_k([], set(), 0),
        lambda: hit_rate_at_k([], set(), 0),
        lambda: evaluate_retrieval([], set(), 0),
    ],
)
def test_invalid_k_is_rejected(metric):
    with pytest.raises(ValueError, match="k must be at least 1"):
        metric()
