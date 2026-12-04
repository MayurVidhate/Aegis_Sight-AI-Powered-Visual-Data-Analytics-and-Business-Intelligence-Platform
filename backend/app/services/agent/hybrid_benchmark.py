
from __future__ import annotations

from typing import Any

from app.services.agent.benchmark_dataset import (
    BENCHMARK_DATASET,
    evaluate_retrieval,
)
from app.services.knowledge import hybrid_search
from app.services.vector_store import add_chunks_to_vector_store


def run_hybrid_benchmark(
    chunks: list[dict[str, Any]],
    chroma_client: Any,
    k: int = 3,
) -> dict[str, Any]:
    """
    Evaluate actual hybrid retrieval against the 11-question benchmark.

    Uses only the explicitly supplied Chroma client.
    Does not access or write to production SQLite or production Chroma.
    """

    if k < 1:
        raise ValueError("k must be at least 1")

    if not chunks:
        raise ValueError("No document chunks supplied for evaluation")

    # Index chunks into the caller-provided isolated Chroma collection.
    add_chunks_to_vector_store(chunks, client=chroma_client)

    query_results: list[dict[str, Any]] = []
    metric_results: list[dict[str, float]] = []

    for item in BENCHMARK_DATASET:
        question = item["question"]

        relevant_passages = set(item["relevant_passages"])

        hits = hybrid_search(
            query=question,
            chunks=chunks,
            limit=k,
            chroma_client=chroma_client,
        )

        retrieved_passages = [
            (
                hit.document_name,
                hit.page_number,
                hit.chunk_index,
            )
            for hit in hits[:k]
        ]

        metrics = evaluate_retrieval(
            retrieved=retrieved_passages,
            relevant=relevant_passages,
            k=k,
        )

        metric_results.append(metrics)

        query_results.append(
            {
                "question": question,
                "relevant_passages": sorted(relevant_passages),
                "retrieved_passages": retrieved_passages,
                **metrics,
            }
        )

    metric_names = [
        "precision_at_k",
        "recall_at_k",
        "reciprocal_rank",
        "hit_rate_at_k",
    ]

    averages = {
        f"mean_{name}": round(
            sum(result[name] for result in metric_results)
            / len(metric_results),
            4,
        )
        for name in metric_names
    }

    return {
        "dataset_name": "Aegis-Sight-Hybrid-Benchmark-v1",
        "retrieval_method": "Hybrid Search (Sparse + Dense + RRF)",
        "total_queries": len(BENCHMARK_DATASET),
        "k": k,
        **averages,
        "queries": query_results,
    }
