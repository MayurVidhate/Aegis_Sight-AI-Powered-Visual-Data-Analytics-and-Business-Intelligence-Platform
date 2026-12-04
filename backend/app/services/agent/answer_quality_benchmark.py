from __future__ import annotations

import re

from typing import Any, Sequence
from unittest.mock import patch

from app.services.agent.answer_quality import (
    evaluate_answer_quality,
    summarize_answer_quality,
)
from app.services.agent.benchmark_dataset import BENCHMARK_DATASET
from app.services.knowledge import perform_semantic_search
from app.services.llm import validate_citations
from app.services.vector_store import add_chunks_to_vector_store


def run_answer_quality_benchmark(
    chunks: Sequence[dict[str, Any]],
    chroma_client: Any,
    k: int = 3,
) -> dict[str, Any]:
    """
    Evaluate generated answers against the fixed safety benchmark dataset.

    Uses the caller-provided Chroma client and forces the deterministic
    offline answer-generation path. Does not modify production storage.
    """
    if k < 1:
        raise ValueError("k must be at least 1")

    if not chunks:
        raise ValueError("chunks must not be empty")

    if chroma_client is None:
        raise ValueError("An isolated Chroma client must be provided")

    indexed_count = add_chunks_to_vector_store(
        chunks,
        client=chroma_client,
    )

    results: list[dict[str, Any]] = []

    # Disable external LLM calls only during this benchmark.
    # The user's configured API key and application settings remain unchanged.
    with patch("app.services.llm._get_api_key", return_value=""):
        for item in BENCHMARK_DATASET:
            question = item["question"]
            required_facts = item["required_facts"]

            search_result = perform_semantic_search(
                question,
                chunks,
                limit=k,
                chroma_client=chroma_client,
            )

            answer = search_result.answer

            retrieved_passages = [
                {
                    "document_id": hit.document_id,
                    "document_name": hit.document_name,
                    "page_number": hit.page_number,
                    "chunk_index": hit.chunk_index,
                    "passage": hit.passage,
                }
                for hit in search_result.hits
            ]

            has_citation = bool(
                re.search(
                    r"(?:\[\s*)?(?:Source|Sources):",
                    answer,
                    re.IGNORECASE,
                )
            )

            citation_valid = (
                validate_citations(answer, retrieved_passages)
                if has_citation
                else None
            )

            quality = evaluate_answer_quality(
                question=question,
                answer=answer,
                retrieved_passages=retrieved_passages,
                required_facts=required_facts,
                citation_valid=citation_valid,
                citation_present=has_citation,
            )

            results.append(
                {
                    "question": question,
                    "answer": answer,
                    "retrieved_count": len(retrieved_passages),
                    "retrieved_passages": retrieved_passages,
                    "quality": quality,
                }
            )

    summary = summarize_answer_quality(
        [result["quality"] for result in results]
    )

    return {
        "indexed_chunks": indexed_count,
        "total_questions": len(results),
        "k": k,
        "summary": summary,
        "results": results,
    }
