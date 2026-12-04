from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any, Sequence

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.config import DATA_DIR, settings
from app.services.embeddings import generate_embedding, generate_embeddings_batch

logger = logging.getLogger("aegis_sight.vector_store")

COLLECTION_NAME = "safety_document_chunks"
CHROMA_DIR = getattr(settings, "chroma_dir", None) or (DATA_DIR / "chroma")

_client: chromadb.PersistentClient | None = None


def get_chroma_client(
    persist_directory: Path | str | None = None,
) -> chromadb.PersistentClient:
    """
    Returns a persistent ChromaDB client.
    If persist_directory is provided, returns a client isolated to that directory (used for testing).
    Otherwise returns the singleton client pointed at the application ChromaDB storage.
    """
    global _client
    if persist_directory is not None:
        target_dir = str(persist_directory)
        Path(target_dir).mkdir(parents=True, exist_ok=True)
        return chromadb.PersistentClient(
            path=target_dir,
            settings=ChromaSettings(
                anonymized_telemetry=False,
                allow_reset=True,
            ),
        )

    if _client is None:
        target_dir = str(CHROMA_DIR)
        Path(target_dir).mkdir(parents=True, exist_ok=True)
        _client = chromadb.PersistentClient(
            path=target_dir,
            settings=ChromaSettings(
                anonymized_telemetry=False,
                allow_reset=True,
            ),
        )
        logger.info("ChromaDB PersistentClient initialized at: %s", target_dir)

    return _client


def set_chroma_client(client: chromadb.PersistentClient | None) -> None:
    """Sets or overrides the singleton persistent ChromaDB client (used for test isolation)."""
    global _client
    _client = client


def reset_chroma_client() -> None:
    """Resets the singleton persistent ChromaDB client."""
    global _client
    _client = None


def get_chunks_collection(client: chromadb.PersistentClient | None = None):
    """
    Retrieves or creates the safety_document_chunks collection.
    """
    c = client or get_chroma_client()
    return c.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"description": "Vectorized passages from workplace safety manuals & SOPs"},
    )


def build_chunk_vector_id(document_id: str, chunk_index: int) -> str:
    """
    Produces deterministic unique identifier for a document chunk.
    Example: chk_7050eaba-bb64-40dc-a79a-f6ce765f7e98_0
    """
    return f"chk_{document_id}_{chunk_index}"


def add_chunks_to_vector_store(
    chunks: Sequence[dict[str, Any]],
    client: chromadb.PersistentClient | None = None,
) -> int:
    """
    Generates dense embeddings and upserts document chunks into ChromaDB.
    Expected chunk format:
      {
        "document_id": str,
        "document_name": str,
        "page_number": int,
        "chunk_index": int,
        "text": str,
      }
    Returns count of added/updated vectors.
    """
    if not chunks:
        return 0

    collection = get_chunks_collection(client)
    texts = [c["text"] for c in chunks]
    embeddings = generate_embeddings_batch(texts)

    ids: list[str] = []
    documents: list[str] = []
    metadatas: list[dict[str, Any]] = []

    for c in chunks:
        cid = build_chunk_vector_id(str(c["document_id"]), int(c.get("chunk_index", 0)))
        ids.append(cid)
        documents.append(c["text"])
        metadatas.append(
            {
                "document_id": str(c["document_id"]),
                "document_name": str(c.get("document_name", "")),
                "page_number": int(c.get("page_number", 1)),
                "chunk_index": int(c.get("chunk_index", 0)),
                "source": str(c.get("document_name", "manual")),
            }
        )

    # Use idempotent upsert
    collection.upsert(
        ids=ids,
        documents=documents,
        embeddings=embeddings,
        metadatas=metadatas,
    )
    logger.info("Upserted %d chunk vector(s) into collection '%s'.", len(ids), COLLECTION_NAME)
    return len(ids)


def query_vector_store(
    query_text: str,
    n_results: int = 8,
    where: dict[str, Any] | None = None,
    client: chromadb.PersistentClient | None = None,
) -> list[dict[str, Any]]:
    """
    Performs dense vector cosine/L2 search against stored chunk embeddings.
    Returns ranked list of hit dictionaries:
      {
        "id": str,
        "document_id": str,
        "document_name": str,
        "page_number": int,
        "chunk_index": int,
        "passage": str,
        "distance": float,
        "similarity_score": float,  # normalized 0.0 - 1.0
      }
    """
    clean_q = (query_text or "").strip()
    if not clean_q:
        return []

    collection = get_chunks_collection(client)
    total_count = collection.count()
    if total_count == 0:
        return []

    query_vec = generate_embedding(clean_q)
    fetch_k = min(n_results, total_count)

    kwargs: dict[str, Any] = {
        "query_embeddings": [query_vec],
        "n_results": fetch_k,
        "include": ["documents", "metadatas", "distances"],
    }
    if where:
        kwargs["where"] = where

    res = collection.query(**kwargs)

    hits: list[dict[str, Any]] = []
    if not res or not res["ids"] or not res["ids"][0]:
        return hits

    ids = res["ids"][0]
    docs = res["documents"][0] if res.get("documents") else [""] * len(ids)
    metas = res["metadatas"][0] if res.get("metadatas") else [{}] * len(ids)
    dists = res["distances"][0] if res.get("distances") else [0.0] * len(ids)

    for i in range(len(ids)):
        dist = float(dists[i])
        # Normalized similarity for L2 distance: 1 / (1 + dist)
        similarity = max(0.0, min(1.0, 1.0 / (1.0 + dist)))

        meta = metas[i] or {}
        hits.append(
            {
                "id": ids[i],
                "document_id": meta.get("document_id", ""),
                "document_name": meta.get("document_name", ""),
                "page_number": int(meta.get("page_number", 1)),
                "chunk_index": int(meta.get("chunk_index", 0)),
                "passage": docs[i],
                "distance": dist,
                "similarity_score": round(similarity, 4),
            }
        )

    return hits


def get_chunk_by_id(
    vector_id: str,
    client: chromadb.PersistentClient | None = None,
) -> dict[str, Any] | None:
    """
    Fetches a single chunk record by its deterministic vector ID.
    """
    collection = get_chunks_collection(client)
    res = collection.get(ids=[vector_id], include=["documents", "metadatas"])
    if not res or not res["ids"]:
        return None

    meta = res["metadatas"][0] if res.get("metadatas") else {}
    doc = res["documents"][0] if res.get("documents") else ""
    return {
        "id": res["ids"][0],
        "document_id": meta.get("document_id", ""),
        "document_name": meta.get("document_name", ""),
        "page_number": int(meta.get("page_number", 1)),
        "chunk_index": int(meta.get("chunk_index", 0)),
        "passage": doc,
    }


def delete_document_vectors(
    document_id: str,
    client: chromadb.PersistentClient | None = None,
    verify: bool = True,
) -> int:
    """
    Removes all vectors belonging to a deleted document by document_id metadata filter.
    Verifies that the deletion succeeded and raises RuntimeError if deletion fails
    or leaves orphan vectors behind.
    Handles non-existent vectors safely without raising errors (returns 0).
    Never affects vectors belonging to other documents.
    """
    if not document_id:
        return 0

    try:
        collection = get_chunks_collection(client)
        existing = collection.get(where={"document_id": str(document_id)})
        count_before = len(existing["ids"]) if existing and existing.get("ids") else 0

        if count_before > 0:
            collection.delete(where={"document_id": str(document_id)})
            logger.info("Deleted %d vector chunks for document_id '%s'", count_before, document_id)
        else:
            logger.debug("No vectors found to delete for document_id '%s'", document_id)

        if verify and count_before > 0:
            remaining = collection.get(where={"document_id": str(document_id)})
            remaining_count = len(remaining["ids"]) if remaining and remaining.get("ids") else 0
            if remaining_count > 0:
                raise RuntimeError(
                    f"ChromaDB deletion incomplete for document '{document_id}': {remaining_count} vector(s) remain."
                )

        return count_before
    except Exception as exc:
        logger.error("Could not delete Chroma vectors for document %s: %s", document_id, exc)
        if isinstance(exc, RuntimeError):
            raise
        raise RuntimeError(f"ChromaDB vector deletion failed for document '{document_id}': {exc}") from exc


def get_document_vector_ids(
    document_id: str,
    client: chromadb.PersistentClient | None = None,
) -> list[str]:
    """
    Returns all vector chunk IDs in ChromaDB belonging to document_id.
    """
    if not document_id:
        return []
    try:
        collection = get_chunks_collection(client)
        res = collection.get(where={"document_id": str(document_id)})
        return list(res["ids"]) if res and res.get("ids") else []
    except Exception as exc:
        logger.error("Error retrieving vector IDs for document %s: %s", document_id, exc)
        return []


def verify_document_vectors_deleted(
    document_id: str,
    client: chromadb.PersistentClient | None = None,
) -> bool:
    """
    Verifies that no vectors remain in ChromaDB for document_id.
    Returns True if 0 vectors exist, False otherwise.
    """
    if not document_id:
        return True
    try:
        collection = get_chunks_collection(client)
        remaining = collection.get(where={"document_id": str(document_id)})
        return not bool(remaining and remaining.get("ids"))
    except Exception as exc:
        logger.error("Error checking remaining vectors for document %s: %s", document_id, exc)
        return False


def reconcile_document_vectors(
    document_id: str,
    db: Session,
    client: chromadb.PersistentClient | None = None,
    auto_cleanup: bool = False,
) -> dict[str, Any]:
    """
    Safe, document-specific reconciliation mechanism.
    1. Identifies vectors belonging to the specified document in ChromaDB.
    2. Checks whether that document still exists in SQLite.
    3. Avoids touching vectors belonging to valid active documents.
    4. Supports cleanup of orphan vectors when auto_cleanup=True and the document is an orphan.
    5. Avoids deleting vectors belonging to any other document (such as test vector chk_test_123_0).
    """
    if not document_id:
        raise ValueError("document_id must not be empty for reconciliation.")

    from app.models import SafetyDocument

    vector_ids = get_document_vector_ids(document_id, client=client)
    doc = db.get(SafetyDocument, document_id)

    in_sqlite = doc is not None
    sqlite_status = doc.status if doc else None

    # Orphan classification:
    # - If vectors exist in ChromaDB but document does not exist in SQLite -> True (orphan)
    # - If document exists in SQLite in pending_deletion or deletion_failed -> True (pending cleanup)
    # - If document exists in SQLite in processed / uploaded / processing -> False (valid active document)
    is_orphan = False
    if len(vector_ids) > 0:
        if not in_sqlite:
            is_orphan = True
        elif sqlite_status in ("pending_deletion", "deletion_failed"):
            is_orphan = True

    result: dict[str, Any] = {
        "document_id": document_id,
        "vector_ids": vector_ids,
        "vector_count": len(vector_ids),
        "in_sqlite": in_sqlite,
        "sqlite_status": sqlite_status,
        "is_orphan": is_orphan,
        "cleaned": False,
        "deleted_count": 0,
        "message": "",
    }

    if not auto_cleanup:
        if is_orphan:
            result["message"] = (
                f"Orphan vectors detected for document '{document_id}' ({len(vector_ids)} vector(s))."
            )
        else:
            result["message"] = (
                f"Document '{document_id}' is consistent (valid in SQLite, status='{sqlite_status}')."
            )
        return result

    # auto_cleanup is True: strictly protect valid documents
    if not is_orphan:
        result["message"] = (
            f"Document '{document_id}' is valid and active in SQLite (status='{sqlite_status}'). "
            "Vectors were preserved and NOT deleted."
        )
        return result

    # Only clean up vectors for this target document
    deleted = delete_document_vectors(document_id, client=client)
    result["cleaned"] = True
    result["deleted_count"] = deleted

    # If document record is in SQLite in pending/failed deletion, finalize SQLite record cleanup
    if doc:
        if doc.stored_path:
            p = Path(doc.stored_path)
            if p.exists():
                p.unlink(missing_ok=True)
        try:
            db.delete(doc)
            db.commit()
            result["in_sqlite"] = False
            result["sqlite_status"] = "deleted"
        except Exception as exc:
            db.rollback()
            logger.warning("Failed to remove SQLite document %s during orphan cleanup: %s", document_id, exc)

    result["message"] = f"Successfully cleaned {deleted} orphan vector(s) for document '{document_id}'."
    return result


def scan_orphan_vectors(
    db: Session,
    client: chromadb.PersistentClient | None = None,
) -> list[dict[str, Any]]:
    """
    Scans the ChromaDB collection to identify any documents with orphan vectors.
    READ-ONLY: Does not perform any deletion.
    """
    collection = get_chunks_collection(client)
    all_chunks = collection.get(include=["metadatas"])
    metadatas = all_chunks.get("metadatas") or []

    doc_ids = set()
    for meta in metadatas:
        if meta and meta.get("document_id"):
            doc_ids.add(str(meta["document_id"]))

    orphans: list[dict[str, Any]] = []
    for doc_id in sorted(doc_ids):
        audit = reconcile_document_vectors(doc_id, db=db, client=client, auto_cleanup=False)
        if audit["is_orphan"]:
            orphans.append(audit)

    return orphans


def sync_document_vectors(
    document_id: str,
    chunks: Sequence[dict[str, Any]],
    client: chromadb.PersistentClient | None = None,
) -> int:
    """
    Synchronizes vector embeddings for a document in ChromaDB during ingestion or reprocessing.
    1. Removes any existing vectors for this document_id (purges obsolete chunks from earlier versions).
    2. Generates embeddings and upserts the fresh chunks with metadata.
    3. Guarantees other documents' vectors are completely unaffected.
    Raises RuntimeError if embedding generation or vector storage fails.
    """
    if not document_id:
        raise ValueError("document_id must not be empty for vector synchronization.")

    collection = get_chunks_collection(client)

    # 1. Purge existing vectors for this document to prevent duplicate or obsolete chunks
    try:
        existing = collection.get(where={"document_id": str(document_id)})
        if existing and existing.get("ids"):
            collection.delete(ids=existing["ids"])
            logger.info(
                "Purged %d existing vector(s) for document '%s' before re-sync.",
                len(existing["ids"]),
                document_id,
            )
    except Exception as exc:
        logger.warning("Error purging previous vectors for document %s: %s", document_id, exc)
        raise RuntimeError(f"Failed to clear existing vectors for document {document_id}: {exc}") from exc

    if not chunks:
        logger.info("No chunks provided for document %s; vectors cleared.", document_id)
        return 0

    # 2. Add fresh chunks
    try:
        added = add_chunks_to_vector_store(chunks, client=client)
        logger.info("Synchronized %d vector(s) for document %s.", added, document_id)
        return added
    except Exception as exc:
        logger.error("Failed to synchronize vectors for document %s: %s", document_id, exc)
        # Attempt to roll back any partial additions for this document
        try:
            partial = collection.get(where={"document_id": str(document_id)})
            if partial and partial.get("ids"):
                collection.delete(ids=partial["ids"])
        except Exception:
            pass
        raise RuntimeError(f"Vector store synchronization failed for document {document_id}: {exc}") from exc


def count_vectors(client: chromadb.PersistentClient | None = None) -> int:
    """
    Returns total chunk count in vector collection.
    """
    try:
        return get_chunks_collection(client).count()
    except Exception:
        return 0
