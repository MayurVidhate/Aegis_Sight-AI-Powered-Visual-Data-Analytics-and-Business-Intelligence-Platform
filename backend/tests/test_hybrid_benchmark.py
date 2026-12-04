
from __future__ import annotations

import pytest
from sqlalchemy.orm import Session

from app.models import DocumentChunk, SafetyDocument
from app.services.agent.benchmark_dataset import BENCHMARK_DATASET
from app.services.agent.hybrid_benchmark import run_hybrid_benchmark


def load_test_chunks(db_session: Session) -> list[dict]:
    """Load safety document chunks from the isolated test database."""

    rows = (
        db_session.query(DocumentChunk, SafetyDocument)
        .join(
            SafetyDocument,
            DocumentChunk.document_id == SafetyDocument.id,
        )
        .filter(SafetyDocument.status == "processed")
        .order_by(
            SafetyDocument.original_filename,
            DocumentChunk.page_number,
            DocumentChunk.chunk_index,
        )
        .all()
    )

    return [
        {
            "document_id": doc.id,
            "document_name": doc.original_filename,
            "page_number": chunk.page_number,
            "chunk_index": chunk.chunk_index,
            "text": chunk.text,
        }
        for chunk, doc in rows
    ]


def test_hybrid_benchmark_runs_against_isolated_chroma(
    db_session: Session,
    isolate_chroma_store,
):
    """Run all benchmark questions using temporary Chroma storage."""

    chunks = load_test_chunks(db_session)

    assert chunks, "Test database contains no processed safety document chunks"

    result = run_hybrid_benchmark(
        chunks=chunks,
        chroma_client=isolate_chroma_store,
        k=3,
    )

    assert result["dataset_name"] == "Aegis-Sight-Hybrid-Benchmark-v1"
    assert result["total_queries"] == len(BENCHMARK_DATASET)
    assert result["total_queries"] == 11
    assert result["k"] == 3

    assert len(result["queries"]) == 11

    for metric in (
        "mean_precision_at_k",
        "mean_recall_at_k",
        "mean_reciprocal_rank",
        "mean_hit_rate_at_k",
    ):
        assert 0.0 <= result[metric] <= 1.0

    for query in result["queries"]:
        assert query["question"]
        assert query["relevant_passages"]
        assert len(query["retrieved_passages"]) <= 3

        for metric in (
            "precision_at_k",
            "recall_at_k",
            "reciprocal_rank",
            "hit_rate_at_k",
        ):
            assert 0.0 <= query[metric] <= 1.0


def test_hybrid_benchmark_rejects_invalid_k(isolate_chroma_store):
    with pytest.raises(ValueError, match="k must be at least 1"):
        run_hybrid_benchmark(
            chunks=[{"text": "test"}],
            chroma_client=isolate_chroma_store,
            k=0,
        )


def test_hybrid_benchmark_rejects_empty_chunks(isolate_chroma_store):
    with pytest.raises(ValueError, match="No document chunks"):
        run_hybrid_benchmark(
            chunks=[],
            chroma_client=isolate_chroma_store,
            k=3,
        )
