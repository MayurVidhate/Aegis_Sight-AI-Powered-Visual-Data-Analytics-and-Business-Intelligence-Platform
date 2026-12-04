
from __future__ import annotations

import sqlite3
import tempfile
from pathlib import Path
import sys

import chromadb
from chromadb.config import Settings

# Add the backend directory to Python's import path.
BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.services.agent.hybrid_benchmark import run_hybrid_benchmark


def load_production_chunks_read_only() -> list[dict]:
    """Read processed safety chunks without modifying production SQLite."""

    backend_dir = Path(__file__).resolve().parents[1]
    database_path = backend_dir / "data" / "app.db"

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
    print("=" * 65)
    print("AEGIS SIGHT - HYBRID RAG BENCHMARK")
    print("=" * 65)

    chunks = load_production_chunks_read_only()

    print(f"\nLoaded document chunks: {len(chunks)}")

    if not chunks:
        raise RuntimeError("No processed document chunks were found.")

    print("\nCreating isolated temporary Chroma database...")

    with tempfile.TemporaryDirectory(
        prefix="aegis_hybrid_benchmark_"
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

        print("\nRunning hybrid retrieval benchmark...")
        print("Questions: 11")
        print("Retrieval method: Sparse + Dense + RRF")
        print("K: 3")

        try:
            results = run_hybrid_benchmark(
                chunks=chunks,
                chroma_client=chroma_client,
                k=3,
            )
        finally:
            # Release Chroma database handles before temporary directory cleanup.
            chroma_client.close()

        print("\n" + "=" * 65)
        print("OVERALL BENCHMARK RESULTS")
        print("=" * 65)

        print(f"Dataset: {results['dataset_name']}")
        print(f"Total questions: {results['total_queries']}")
        print(f"K: {results['k']}")

        print(
            f"\nMean Precision@3: "
            f"{results['mean_precision_at_k']:.4f}"
        )
        print(
            f"Mean Recall@3: "
            f"{results['mean_recall_at_k']:.4f}"
        )
        print(
            f"Mean MRR: "
            f"{results['mean_reciprocal_rank']:.4f}"
        )
        print(
            f"Mean Hit Rate@3: "
            f"{results['mean_hit_rate_at_k']:.4f}"
        )

        print("\n" + "=" * 65)
        print("QUESTION-WISE RESULTS")
        print("=" * 65)

        for index, query in enumerate(
            results["queries"],
            start=1,
        ):
            print(f"\n{index}. {query['question']}")

            print(
                f"   Precision@3: {query['precision_at_k']:.4f}"
            )
            print(
                f"   Recall@3: {query['recall_at_k']:.4f}"
            )
            print(
                f"   Reciprocal Rank: "
                f"{query['reciprocal_rank']:.4f}"
            )
            print(
                f"   Hit Rate@3: {query['hit_rate_at_k']:.4f}"
            )

            print("   Retrieved passages:")

            for passage in query["retrieved_passages"]:
                print(
                    f"      - {passage[0]} | "
                    f"Page {passage[1]} | "
                    f"Chunk {passage[2]}"
                )

        print("\n" + "=" * 65)
        print("BENCHMARK COMPLETED")
        print("=" * 65)

    print("\nTemporary Chroma database cleaned up.")
    print("Production SQLite and Chroma were not modified.")


if __name__ == "__main__":
    main()
