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


def collection_name_for_org(organization_id: int | None = None) -> str:
    """
    Returns an isolated ChromaDB collection name for an organization.
    Organization A and Organization B never share a collection.
    Falls back to the legacy collection name only when organization_id is None.
    """
    if organization_id is None:
        return COLLECTION_NAME
    return f"org_{int(organization_id)}_safety_chunks"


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


def get_chunks_collection(
    client: chromadb.PersistentClient | None = None,
    organization_id: int | None = None,
):
    """
    Retrieves or creates the organization-scoped vector collection.
    """
    c = client or get_chroma_client()
    name = collection_name_for_org(organization_id)
    meta = {
        "description": (
            f"Vectorized workplace safety passages for organization {organization_id}"
            if organization_id is not None
            else "Vectorized passages from workplace safety manuals & SOPs"
        )
    }
    if organization_id is not None:
        meta["organization_id"] = str(int(organization_id))
    return c.get_or_create_collection(name=name, metadata=meta)


def _merge_org_where(where: dict[str, Any] | None, organization_id: int | None) -> dict[str, Any] | None:
    if organization_id is None:
        return where
    org_filter = {"organization_id": int(organization_id)}
    if not where:
        return org_filter
    return {"$and": [org_filter, where]}


def build_chunk_vector_id(document_id: str, chunk_index: int) -> str:
    """
    Produces deterministic unique identifier for a document chunk.
    """
    return f"chk_{document_id}_{chunk_index}"


def add_chunks_to_vector_store(
    chunks: Sequence[dict[str, Any]],
    client: chromadb.PersistentClient | None = None,
    organization_id: int | None = None,
) -> int:
    """
    Generates dense embeddings and upserts document chunks into the organization's ChromaDB collection.
    """
    if not chunks:
        return 0

    collection = get_chunks_collection(client, organization_id=organization_id)
    col_name = collection_name_for_org(organization_id)
    texts = [c["text"] for c in chunks]
    embeddings = generate_embeddings_batch(texts)

    ids: list[str] = []
    documents: list[str] = []
    metadatas: list[dict[str, Any]] = []

    for c in chunks:
        cid = build_chunk_vector_id(str(c["document_id"]), int(c.get("chunk_index", 0)))
        ids.append(cid)
        documents.append(c["text"])
        meta: dict[str, Any] = {
            "document_id": str(c["document_id"]),
            "document_name": str(c.get("document_name", "")),
            "page_number": int(c.get("page_number", 1)),
            "chunk_index": int(c.get("chunk_index", 0)),
            "source": str(c.get("document_name", "manual")),
        }
        org_val = organization_id if organization_id is not None else c.get("organization_id")
        if org_val is not None:
            meta["organization_id"] = int(org_val)
        metadatas.append(meta)

    collection.upsert(
        ids=ids,
        documents=documents,
        embeddings=embeddings,
        metadatas=metadatas,
    )
    logger.info("Upserted %d chunk vector(s) into collection '%s'.", len(ids), col_name)
    return len(ids)


def query_vector_store(
    query_text: str,
    n_results: int = 8,
    where: dict[str, Any] | None = None,
    client: chromadb.PersistentClient | None = None,
    organization_id: int | None = None,
) -> list[dict[str, Any]]:
    """
    Performs dense vector search strictly scoped to the given organization's collection and metadata filter.
    """
    clean_q = (query_text or "").strip()
    if not clean_q:
        return []

    collection = get_chunks_collection(client, organization_id=organization_id)
    total_count = collection.count()
    if total_count == 0:
        return []

    query_vec = generate_embedding(clean_q)
    fetch_k = min(n_results, total_count)

    scoped_where = _merge_org_where(where, organization_id)
    kwargs: dict[str, Any] = {
        "query_embeddings": [query_vec],
        "n_results": fetch_k,
        "include": ["documents", "metadatas", "distances"],
    }
    if scoped_where:
        kwargs["where"] = scoped_where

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
        similarity = max(0.0, min(1.0, 1.0 / (1.0 + dist)))

        meta = metas[i] or {}
        # Final defense-in-depth verification of organization ownership
        if organization_id is not None and meta.get("organization_id") is not None:
            if int(meta["organization_id"]) != int(organization_id):
                continue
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
    organization_id: int | None = None,
) -> dict[str, Any] | None:
    """Fetches a single chunk record by its deterministic vector ID."""
    collection = get_chunks_collection(client, organization_id=organization_id)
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
    organization_id: int | None = None,
) -> int:
    """
    Removes all vectors belonging to a deleted document inside its organization collection.
    """
    if not document_id:
        return 0

    try:
        collection = get_chunks_collection(client, organization_id=organization_id)
        doc_filter = _merge_org_where({"document_id": str(document_id)}, organization_id)
        existing = collection.get(where=doc_filter)
        count_before = len(existing["ids"]) if existing and existing.get("ids") else 0

        if count_before > 0:
            collection.delete(where=doc_filter)
            logger.info(
                "Deleted %d vector chunks for document_id '%s' (org=%s)",
                count_before,
                document_id,
                organization_id,
            )
        else:
            logger.debug("No vectors found to delete for document_id '%s'", document_id)

        if verify and count_before > 0:
            remaining = collection.get(where=doc_filter)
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
    organization_id: int | None = None,
) -> list[str]:
    """Returns all vector chunk IDs in ChromaDB belonging to document_id."""
    if not document_id:
        return []
    try:
        collection = get_chunks_collection(client, organization_id=organization_id)
        doc_filter = _merge_org_where({"document_id": str(document_id)}, organization_id)
        res = collection.get(where=doc_filter)
        return list(res["ids"]) if res and res.get("ids") else []
    except Exception as exc:
        logger.error("Error retrieving vector IDs for document %s: %s", document_id, exc)
        return []


def verify_document_vectors_deleted(
    document_id: str,
    client: chromadb.PersistentClient | None = None,
    organization_id: int | None = None,
) -> bool:
    """Verifies that no vectors remain in ChromaDB for document_id."""
    if not document_id:
        return True
    try:
        collection = get_chunks_collection(client, organization_id=organization_id)
        doc_filter = _merge_org_where({"document_id": str(document_id)}, organization_id)
        remaining = collection.get(where=doc_filter)
        return not bool(remaining and remaining.get("ids"))
    except Exception as exc:
        logger.error("Error checking remaining vectors for document %s: %s", document_id, exc)
        return False


def reconcile_document_vectors(
    document_id: str,
    db: Session,
    client: chromadb.PersistentClient | None = None,
    auto_cleanup: bool = False,
    organization_id: int | None = None,
) -> dict[str, Any]:
    """Safe, document-specific reconciliation scoped to an organization collection."""
    if not document_id:
        raise ValueError("document_id must not be empty for reconciliation.")

    from app.models import SafetyDocument

    doc = db.get(SafetyDocument, document_id)
    effective_org = organization_id if organization_id is not None else (doc.organization_id if doc else None)
    vector_ids = get_document_vector_ids(document_id, client=client, organization_id=effective_org)

    in_sqlite = doc is not None
    sqlite_status = doc.status if doc else None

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

    if not is_orphan:
        result["message"] = (
            f"Document '{document_id}' is valid and active in SQLite (status='{sqlite_status}'). "
            "Vectors were preserved and NOT deleted."
        )
        return result

    deleted = delete_document_vectors(document_id, client=client, organization_id=effective_org)
    result["cleaned"] = True
    result["deleted_count"] = deleted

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
    organization_id: int | None = None,
) -> list[dict[str, Any]]:
    """Scans the ChromaDB collection to identify any documents with orphan vectors (read-only)."""
    collection = get_chunks_collection(client, organization_id=organization_id)
    all_chunks = collection.get(include=["metadatas"])
    metadatas = all_chunks.get("metadatas") or []

    doc_ids = set()
    for meta in metadatas:
        if meta and meta.get("document_id"):
            doc_ids.add(str(meta["document_id"]))

    orphans: list[dict[str, Any]] = []
    for doc_id in sorted(doc_ids):
        audit = reconcile_document_vectors(
            doc_id, db=db, client=client, auto_cleanup=False, organization_id=organization_id
        )
        if audit["is_orphan"]:
            orphans.append(audit)

    return orphans


def sync_document_vectors(
    document_id: str,
    chunks: Sequence[dict[str, Any]],
    client: chromadb.PersistentClient | None = None,
    organization_id: int | None = None,
) -> int:
    """
    Synchronizes vector embeddings for a document inside its organization's ChromaDB collection.
    """
    if not document_id:
        raise ValueError("document_id must not be empty for vector synchronization.")

    collection = get_chunks_collection(client, organization_id=organization_id)
    doc_filter = _merge_org_where({"document_id": str(document_id)}, organization_id)

    try:
        existing = collection.get(where=doc_filter)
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

    try:
        added = add_chunks_to_vector_store(chunks, client=client, organization_id=organization_id)
        logger.info("Synchronized %d vector(s) for document %s (org=%s).", added, document_id, organization_id)
        return added
    except Exception as exc:
        logger.error("Failed to synchronize vectors for document %s: %s", document_id, exc)
        try:
            partial = collection.get(where=doc_filter)
            if partial and partial.get("ids"):
                collection.delete(ids=partial["ids"])
        except Exception:
            pass
        raise RuntimeError(f"Vector store synchronization failed for document {document_id}: {exc}") from exc


def count_vectors(
    client: chromadb.PersistentClient | None = None,
    organization_id: int | None = None,
) -> int:
    """Returns total chunk count in the organization's vector collection."""
    try:
        return get_chunks_collection(client, organization_id=organization_id).count()
    except Exception:
        return 0


def migrate_legacy_vectors_to_org(
    organization_id: int,
    client: chromadb.PersistentClient | None = None,
) -> int:
    """
    Safely copies vectors from the legacy global collection ('safety_document_chunks')
    into 'org_{organization_id}_safety_chunks' without deleting the legacy backup collection.
    """
    c = client or get_chroma_client()
    names = {getattr(item, "name", str(item)) for item in c.list_collections()}
    if COLLECTION_NAME not in names:
        return 0
    legacy = c.get_collection(COLLECTION_NAME)
    if legacy.count() == 0:
        return 0
    target = get_chunks_collection(c, organization_id=organization_id)
    if target.count() > 0:
        return 0  # Already migrated

    data = legacy.get(include=["documents", "embeddings", "metadatas"])
    ids = data.get("ids") or []
    if not ids:
        return 0
    docs = data.get("documents") or []
    embs = data.get("embeddings")
    metas = data.get("metadatas") or [{} for _ in ids]
    new_metas = []
    for m in metas:
        nm = dict(m or {})
        nm["organization_id"] = int(organization_id)
        new_metas.append(nm)

    upsert_kwargs: dict[str, Any] = {
        "ids": ids,
        "documents": docs,
        "metadatas": new_metas,
    }
    if embs is not None and len(embs) == len(ids):
        upsert_kwargs["embeddings"] = embs
    target.upsert(**upsert_kwargs)
    logger.info("Copied %d legacy vector(s) into org collection '%s'.", len(ids), collection_name_for_org(organization_id))
    return len(ids)
