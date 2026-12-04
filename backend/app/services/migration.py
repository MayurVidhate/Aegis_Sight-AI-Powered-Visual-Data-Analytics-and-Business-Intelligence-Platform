from __future__ import annotations

import argparse
import logging
import math
import sys
from pathlib import Path
from typing import Any

import chromadb
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import DocumentChunk, SafetyDocument
from app.services.vector_store import (
    CHROMA_DIR,
    COLLECTION_NAME,
    add_chunks_to_vector_store,
    build_chunk_vector_id,
    get_chroma_client,
)

logger = logging.getLogger("aegis_sight.migration")

VECTOR_PAGE_SIZE = 100
_METADATA_TEXT_FIELDS = ("document_id", "document_name", "source")
_METADATA_INT_FIELDS = ("page_number", "chunk_index")


def _collection_names(client: chromadb.PersistentClient) -> set[str]:
    names: set[str] = set()
    for item in client.list_collections():
        name = getattr(item, "name", None)
        names.add(name if isinstance(name, str) else str(item))
    return names


def _readonly_collection(
    chroma_client: chromadb.PersistentClient | None,
) -> Any | None:
    """
    Return the existing chunk collection without creating it or its directory.

    An injected client is listed and opened in place. When no client is injected,
    a missing configured Chroma directory is left untouched and treated as empty.
    """
    client = chroma_client
    if client is None:
        chroma_path = Path(CHROMA_DIR)
        if not chroma_path.exists():
            return None
        client = get_chroma_client()

    if COLLECTION_NAME not in _collection_names(client):
        return None
    return client.get_collection(COLLECTION_NAME)


def _paginate_collection_records(
    collection: Any,
) -> tuple[list[str], list[Any], list[Any]]:
    """Read vector ids, documents, and metadata in pages. Does not write."""
    ids: list[str] = []
    documents: list[Any] = []
    metadatas: list[Any] = []
    seen: set[str] = set()
    offset = 0
    page_size = VECTOR_PAGE_SIZE if VECTOR_PAGE_SIZE >= 1 else 100

    while True:
        page = collection.get(
            limit=page_size,
            offset=offset,
            include=["documents", "metadatas"],
        )
        page_ids = list(page.get("ids") or [])
        if not page_ids:
            break

        page_docs = list(page.get("documents") or [])
        page_metas = list(page.get("metadatas") or [])
        repeated = False
        for index, vector_id in enumerate(page_ids):
            if vector_id in seen:
                repeated = True
                continue
            seen.add(vector_id)
            ids.append(vector_id)
            documents.append(page_docs[index] if index < len(page_docs) else None)
            metadatas.append(page_metas[index] if index < len(page_metas) else None)

        if repeated or len(page_ids) < page_size:
            break
        offset += len(page_ids)

    return ids, documents, metadatas


def _metadata_matches(stored: dict[str, Any] | None, expected: dict[str, Any]) -> bool:
    stored_meta = stored or {}
    expected_source = str(expected["document_name"])
    expected_values = {
        "document_id": str(expected["document_id"]),
        "document_name": str(expected["document_name"]),
        "source": expected_source,
    }
    for field in _METADATA_TEXT_FIELDS:
        raw = stored_meta.get(field)
        if str("" if raw is None else raw) != expected_values[field]:
            return False

    for field in _METADATA_INT_FIELDS:
        raw = stored_meta.get(field)
        try:
            if int(raw) != int(expected[field]):
                return False
        except (TypeError, ValueError):
            return False
    return True


def _load_expected_chunks(
    db: Session,
) -> tuple[list[Any], list[dict[str, Any]], set[str], int]:
    rows = (
        db.query(DocumentChunk, SafetyDocument.original_filename)
        .join(SafetyDocument, DocumentChunk.document_id == SafetyDocument.id)
        .filter(SafetyDocument.status == "processed")
        .order_by(DocumentChunk.document_id, DocumentChunk.chunk_index)
        .all()
    )

    expected_chunks: list[dict[str, Any]] = []
    expected_ids: set[str] = set()
    skipped_count = 0

    for chunk, doc_name in rows:
        text = (chunk.text or "").strip()
        if not text:
            skipped_count += 1
            continue
        vector_id = build_chunk_vector_id(str(chunk.document_id), int(chunk.chunk_index))
        expected_ids.add(vector_id)
        expected_chunks.append(
            {
                "id": vector_id,
                "document_id": str(chunk.document_id),
                "document_name": str(doc_name or ""),
                "page_number": int(chunk.page_number),
                "chunk_index": int(chunk.chunk_index),
                "text": str(chunk.text),
            }
        )

    return rows, expected_chunks, expected_ids, skipped_count


def verify_chromadb_alignment(
    db: Session | None = None,
    chroma_client: chromadb.PersistentClient | None = None,
) -> dict[str, Any]:
    """
    Read-only audit: compares processed SQLite document chunks against the ChromaDB vector collection.
    Identifies expected vector IDs, missing vector IDs, mismatched content, already-indexed vector IDs,
    and orphan vector IDs. Does not modify SQLite or ChromaDB, and does not create a missing collection
    or Chroma directory.
    """
    should_close = False
    if db is None:
        db = SessionLocal()
        should_close = True

    try:
        rows, expected_chunks, expected_ids, skipped_count = _load_expected_chunks(db)

        collection = _readonly_collection(chroma_client)
        if collection is None:
            existing_ids: list[str] = []
            stored_by_id: dict[str, tuple[Any, Any]] = {}
            total_vectors = 0
        else:
            total_vectors = int(collection.count())
            if total_vectors > 0:
                existing_ids, documents, metadatas = _paginate_collection_records(collection)
                stored_by_id = {
                    vector_id: (documents[index], metadatas[index])
                    for index, vector_id in enumerate(existing_ids)
                }
            else:
                existing_ids = []
                stored_by_id = {}

        existing_id_set = set(existing_ids)
        already_indexed: set[str] = set()
        missing_ids: set[str] = set()
        mismatched_ids: set[str] = set()

        for chunk in expected_chunks:
            vector_id = chunk["id"]
            if vector_id not in existing_id_set:
                missing_ids.add(vector_id)
                continue
            stored_text, stored_meta = stored_by_id[vector_id]
            text_value = "" if stored_text is None else str(stored_text)
            if text_value == chunk["text"] and _metadata_matches(stored_meta, chunk):
                already_indexed.add(vector_id)
            else:
                mismatched_ids.add(vector_id)

        orphan_ids = existing_id_set - expected_ids

        return {
            "total_chunks_found": len(rows),
            "valid_chunks": len(expected_chunks),
            "skipped_empty_chunks": skipped_count,
            "expected_vector_count": len(expected_ids),
            "already_indexed_count": len(already_indexed),
            "missing_vector_count": len(missing_ids),
            "missing_vector_ids": sorted(missing_ids),
            "mismatched_vector_count": len(mismatched_ids),
            "mismatched_vector_ids": sorted(mismatched_ids),
            "orphan_vector_count": len(orphan_ids),
            "orphan_vector_ids": sorted(orphan_ids),
            "vector_db_total": total_vectors,
            "is_aligned": len(missing_ids) == 0 and len(mismatched_ids) == 0,
            "expected_chunks": expected_chunks,
        }
    finally:
        if should_close:
            db.close()


def _validate_batch_size(batch_size: int) -> None:
    if batch_size < 1:
        raise ValueError("batch_size must be greater than or equal to 1")


def backfill_chromadb_from_sqlite(
    db: Session | None = None,
    chroma_client: chromadb.PersistentClient | None = None,
    execute: bool = False,
    batch_size: int = 50,
) -> dict[str, Any]:
    """
    Backfills existing SQLite DocumentChunk records into the ChromaDB vector database.
    Safe and idempotent: runs without modifying SQLite records, uploaded files, or YOLO models.
    Does not delete orphan vectors or rewrite vectors whose id, text, and metadata already match.

    Modes:
    - Default (execute=False): Dry-run mode. Audits records, identifies missing and mismatched
      vectors, calculates batch plans, and reports existing/missing/orphan IDs without writing.
    - Execution (execute=True): Batched upsert mode. Encodes and upserts only missing or
      mismatched chunks in batches of batch_size (default 50), tracks batch failures, and
      verifies final vector IDs, text, and metadata.
    """
    _validate_batch_size(batch_size)
    audit = verify_chromadb_alignment(db=db, chroma_client=chroma_client)
    chunks_to_write = audit["missing_vector_count"] + audit["mismatched_vector_count"]

    summary: dict[str, Any] = {
        "mode": "execute" if execute else "dry_run",
        "total_chunks_found": audit["total_chunks_found"],
        "valid_chunks": audit["valid_chunks"],
        "skipped_chunks": audit["skipped_empty_chunks"],
        "already_indexed_count": audit["already_indexed_count"],
        "missing_chunks_count": audit["missing_vector_count"],
        "missing_vector_ids": audit["missing_vector_ids"],
        "mismatched_vector_count": audit["mismatched_vector_count"],
        "mismatched_vector_ids": audit["mismatched_vector_ids"],
        "orphan_vector_count": audit["orphan_vector_count"],
        "orphan_vector_ids": audit["orphan_vector_ids"],
        "vector_db_total": audit["vector_db_total"],
        "indexed_chunks": 0,
        "failed_chunks": 0,
        "failed_batches": [],
        "batches_processed": 0,
        "verification_passed": audit["is_aligned"],
        "success": True,
    }

    if not execute:
        summary["batches_planned"] = (
            math.ceil(chunks_to_write / batch_size) if chunks_to_write else 0
        )
        logger.info(
            "Dry-run audit complete: %d chunks found (%d valid, %d skipped). "
            "%d missing, %d mismatched, %d already indexed, %d orphan.",
            audit["total_chunks_found"],
            audit["valid_chunks"],
            audit["skipped_empty_chunks"],
            audit["missing_vector_count"],
            audit["mismatched_vector_count"],
            audit["already_indexed_count"],
            audit["orphan_vector_count"],
        )
        return summary

    rewrite_ids = set(audit["missing_vector_ids"]) | set(audit["mismatched_vector_ids"])
    expected_chunks = [chunk for chunk in audit["expected_chunks"] if chunk["id"] in rewrite_ids]
    total_to_process = len(expected_chunks)
    total_batches = math.ceil(total_to_process / batch_size) if total_to_process else 0
    summary["batches_planned"] = total_batches

    if not expected_chunks:
        logger.info("No missing or mismatched document chunks found in SQLite to backfill.")
    else:
        for b_idx in range(total_batches):
            batch = expected_chunks[b_idx * batch_size : (b_idx + 1) * batch_size]
            try:
                added = add_chunks_to_vector_store(batch, client=chroma_client)
                summary["indexed_chunks"] += added
                summary["batches_processed"] += 1
                logger.info("Batch %d/%d: Upserted %d chunk(s).", b_idx + 1, total_batches, added)
            except Exception as exc:
                logger.error("Batch %d/%d failed: %s", b_idx + 1, total_batches, exc)
                summary["failed_chunks"] += len(batch)
                summary["failed_batches"].append(
                    {
                        "batch_index": b_idx,
                        "error": str(exc),
                        "vector_ids": [c["id"] for c in batch],
                    }
                )
                summary["success"] = False

    post_audit = verify_chromadb_alignment(db=db, chroma_client=chroma_client)
    summary["vector_db_total"] = post_audit["vector_db_total"]
    summary["still_missing_vector_count"] = post_audit["missing_vector_count"]
    summary["still_missing_vector_ids"] = post_audit["missing_vector_ids"]
    summary["still_mismatched_vector_count"] = post_audit["mismatched_vector_count"]
    summary["still_mismatched_vector_ids"] = post_audit["mismatched_vector_ids"]
    summary["orphan_vector_count"] = post_audit["orphan_vector_count"]
    summary["orphan_vector_ids"] = post_audit["orphan_vector_ids"]
    summary["verification_passed"] = post_audit["is_aligned"] and summary["failed_chunks"] == 0
    if not summary["verification_passed"]:
        summary["success"] = False

    logger.info(
        "ChromaDB backfill complete: %d indexed, %d failed. Total vectors: %d. Verification passed: %s",
        summary["indexed_chunks"],
        summary["failed_chunks"],
        summary["vector_db_total"],
        summary["verification_passed"],
    )
    return summary


def main(
    argv: list[str] | None = None,
    db: Session | None = None,
    chroma_client: chromadb.PersistentClient | None = None,
) -> int:
    parser = argparse.ArgumentParser(
        description="Aegis Sight SQLite-to-ChromaDB Migration & Backfill Service"
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        default=False,
        help="Perform actual ChromaDB backfill writes. Defaults to False (dry-run mode).",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=50,
        help="Batch size for vector upserts (default: 50).",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        default=False,
        help="Perform a read-only alignment audit between SQLite chunks and ChromaDB.",
    )
    args = parser.parse_args(argv)
    _validate_batch_size(args.batch_size)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    if args.verify_only:
        audit = verify_chromadb_alignment(db=db, chroma_client=chroma_client)
        print("\n--- ChromaDB Alignment Audit ---")
        print(f"Total SQLite Chunks:    {audit['total_chunks_found']}")
        print(f"Valid Text Chunks:      {audit['valid_chunks']}")
        print(f"Skipped Empty Chunks:   {audit['skipped_empty_chunks']}")
        print(f"Already Indexed:        {audit['already_indexed_count']}")
        print(f"Missing in ChromaDB:    {audit['missing_vector_count']}")
        print(f"Mismatched in ChromaDB: {audit['mismatched_vector_count']}")
        print(f"Orphan in ChromaDB:     {audit['orphan_vector_count']}")
        print(f"ChromaDB Total Count:   {audit['vector_db_total']}")
        print(f"Aligned:                {audit['is_aligned']}")
        return 0 if audit["is_aligned"] else 1

    res = backfill_chromadb_from_sqlite(
        db=db,
        chroma_client=chroma_client,
        execute=args.execute,
        batch_size=args.batch_size,
    )
    print("\n--- Migration Result ---")
    for key, value in res.items():
        if isinstance(value, list) and len(value) > 10:
            print(f"{key}: [{len(value)} items: {value[:5]}...]")
        else:
            print(f"{key}: {value}")

    if args.execute:
        return 0 if res.get("success") and res.get("verification_passed") else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
