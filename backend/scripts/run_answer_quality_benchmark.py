from __future__ import annotations

import sqlite3
import tempfile
from pathlib import Path
import sys

import chromadb
from chromadb.config import Settings

# Add backend directory to Python import path.
BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.services.agent.answer_quality_benchmark import (
    run_answer_quality_benchmark,
)


def load_production_chunks_read_only() -> list[dict]:
    """Read processed safety chunks without modifying production SQLite."""

    database_path = BACKEND_DIR / "data" / "app.db"

    if not database_path.exists():
        raise FileNotFoundError(
            f"Safety database not found: {database_path}"
        )

    connection = sqlite3.connect(
        f"{database_path.as_uri()}?mode=ro",
        uri=True,
    )

    try:
        rows = connection.execute(
            """
            SELECT
                d.id,
                d.original_filename,
                c.page_number,
                c.chunk_index,
                c.text
            FROM document_chunks AS c
            JOIN safety_documents AS d
                ON c.document_id = d.id
            WHERE d.status = 'processed'
            ORDER BY
                d.original_filename,
                c.page_number,
                c.chunk_index
            """
        ).fetchall()

        return [
            {
                "document_id": row[0],
                "document_name": row[1],
                "page_number": row[2],
                "chunk_index": row[3],
                "text": row[4],
            }
            for row in rows
            if row[4] and row[4].strip()
        ]

    finally:
        connection.close()


def main() -> None:
    print("=" * 70)
    print("AEGIS SIGHT - ANSWER QUALITY BENCHMARK")
    print("=" * 70)

    chunks = load_production_chunks_read_only()

    print(f"\nLoaded document chunks: {len(chunks)}")

    if not chunks:
        raise RuntimeError("No processed document chunks were found.")

    print("\nCreating isolated temporary Chroma database...")

    with tempfile.TemporaryDirectory(
        prefix="aegis_answer_quality_"
    ) as temp_directory:

        chroma_path = Path(temp_directory) / "chroma"

        chroma_client = chromadb.PersistentClient(
            path=str(chroma_path),
            settings=Settings(
                anonymized_telemetry=False,
                allow_reset=True,
            ),
        )

        print("Temporary Chroma database ready.")

        try:
            print("\nRunning answer-quality benchmark...")
            print("Questions: 11")
            print("Retrieval: Sparse + Dense + RRF")
            print("K: 3")
            print("Generation: Offline deterministic fallback")

            results = run_answer_quality_benchmark(
                chunks=chunks,
                chroma_client=chroma_client,
                k=3,
            )

        finally:
            chroma_client.close()

        summary = results["summary"]

        print("\n" + "=" * 70)
        print("OVERALL ANSWER QUALITY RESULTS")
        print("=" * 70)

        print(f"Indexed chunks: {results['indexed_chunks']}")
        print(f"Total questions: {results['total_questions']}")
        print(f"K: {results['k']}")

        print(
            f"\nMean Fact Coverage: "
            f"{summary['mean_fact_coverage']:.4f}"
        )
        print(
            f"Mean Evidence Coverage: "
            f"{summary['mean_evidence_coverage']:.4f}"
        )
        print(
            f"Mean Grounding Coverage: "
            f"{summary['mean_grounding_coverage']:.4f}"
        )
        print(
            f"Mean Relevance Score: "
            f"{summary['mean_relevance_score']:.4f}"
        )

        citation_presence_rate = summary["citation_presence_rate"]

        if citation_presence_rate is None:
            print("\nCitation Presence Rate: Not available")
        else:
            print(
                f"\nCitation Presence Rate: {citation_presence_rate:.4f}"
            )

        citation_rate = summary["citation_validity_rate"]

        if citation_rate is None:
            print("Citation Validity Rate: Not available")
        else:
            print(
                f"Citation Validity Rate: {citation_rate:.4f}"
            )

        print(
            f"Insufficient Evidence Answers: "
            f"{summary['insufficient_evidence_count']}"
        )

        print("\n" + "=" * 70)
        print("QUESTION-WISE ANSWER QUALITY")
        print("=" * 70)

        for index, result in enumerate(
            results["results"],
            start=1,
        ):
            quality = result["quality"]

            print(f"\n{index}. {result['question']}")
            print(f"   Answer: {result['answer']}")

            print(
                f"   Fact Coverage: "
                f"{quality['fact_coverage']:.4f}"
            )
            print(
                f"   Evidence Coverage: "
                f"{quality['evidence_coverage']:.4f}"
            )
            print(
                f"   Grounding Coverage: "
                f"{quality['grounding_coverage']:.4f}"
            )
            print(
                f"   Relevance Score: "
                f"{quality['relevance_score']:.4f}"
            )
            print(
                f"   Retrieved Passages: "
                f"{result['retrieved_count']}"
            )

            for passage_index, passage in enumerate(
                result["retrieved_passages"],
                start=1,
            ):
                print(f"\n   --- Retrieved Passage {passage_index} ---")
                print(f"   Document: {passage['document_name']}")
                print(f"   Page: {passage['page_number']}")
                print(f"   Chunk: {passage['chunk_index']}")
                print(f"   Text: {passage['passage']}")
            print(
                f"   Missing Facts: "
                f"{quality['missing_facts']}"
            )
            print(
                f"   Unsupported Facts: "
                f"{quality['unsupported_answer_facts']}"
            )
            print(
                f"   Citation Valid: "
                f"{quality['citation_valid']}"
            )

        print("\n" + "=" * 70)
        print("BENCHMARK COMPLETED")
        print("=" * 70)

    print("\nTemporary Chroma database cleaned up.")
    print("Production SQLite and Chroma were not modified.")


if __name__ == "__main__":
    main()
