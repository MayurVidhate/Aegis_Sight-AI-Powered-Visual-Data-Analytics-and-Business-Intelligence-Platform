from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import chromadb
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import DocumentChunk, SafetyDocument, User
from app.services.migration import backfill_chromadb_from_sqlite, main, verify_chromadb_alignment
from app.services.vector_store import (
    COLLECTION_NAME,
    add_chunks_to_vector_store,
    count_vectors,
    get_chunks_collection,
)


@pytest.fixture()
def isolated_db() -> Session:
    """Provides a fresh, isolated in-memory SQLite database session."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def isolated_chroma(tmp_path: Path) -> chromadb.PersistentClient:
    """Provides an isolated ChromaDB PersistentClient in a unique temp folder."""
    chroma_dir = tmp_path / "test_migration_chroma"
    chroma_dir.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(
        path=str(chroma_dir),
        settings=chromadb.config.Settings(
            anonymized_telemetry=False,
            allow_reset=True,
        ),
    )


def _seed_sample_documents(db: Session) -> tuple[str, str]:
    """Helper to seed processed and failed documents with chunks into test DB."""
    user = User(
        id=1,
        email="migrator@aegis.com",
        password_hash="dummy_hash",
        full_name="Migration Officer",
    )
    db.add(user)
    db.commit()

    # Document 1: Processed with 2 valid chunks and 1 empty chunk
    doc1 = SafetyDocument(
        id="doc_alpha_101",
        owner_id=user.id,
        original_filename="Turbine_SOP.pdf",
        status="processed",
        stored_path="/tmp/turbine.pdf",
        file_ext=".pdf",
        sha256="sha256_dummy_turbine",
    )
    db.add(doc1)
    db.add(
        DocumentChunk(
            document_id="doc_alpha_101",
            chunk_index=0,
            page_number=1,
            text="Inspect turbine bearing lubricant pressure every 24 hours.",
        )
    )
    db.add(
        DocumentChunk(
            document_id="doc_alpha_101",
            chunk_index=1,
            page_number=2,
            text="Emergency turbine shutdown procedure: pull isolation lever.",
        )
    )
    db.add(
        DocumentChunk(
            document_id="doc_alpha_101",
            chunk_index=2,
            page_number=3,
            text="   ",  # Empty chunk, should be skipped
        )
    )

    # Document 2: Failed status, chunks should be ignored
    doc2 = SafetyDocument(
        id="doc_failed_999",
        owner_id=user.id,
        original_filename="Corrupt_File.pdf",
        status="failed",
        stored_path="/tmp/corrupt.pdf",
        file_ext=".pdf",
        sha256="sha256_dummy_corrupt",
    )
    db.add(doc2)
    db.add(
        DocumentChunk(
            document_id="doc_failed_999",
            chunk_index=0,
            page_number=1,
            text="This text belongs to a failed document and must not be migrated.",
        )
    )

    db.commit()
    return doc1.id, doc2.id


# ==============================================================================
# MIGRATION SERVICE UNIT TESTS
# ==============================================================================


def test_dry_run_performs_no_writes(isolated_db: Session, isolated_chroma: chromadb.PersistentClient):
    """4. Dry-run mode audits SQLite records and reports missing vectors without writing."""
    _seed_sample_documents(isolated_db)

    # Pre-condition: ChromaDB is empty
    assert count_vectors(isolated_chroma) == 0

    res = backfill_chromadb_from_sqlite(
        db=isolated_db,
        chroma_client=isolated_chroma,
        execute=False,
    )

    assert res["mode"] == "dry_run"
    assert res["total_chunks_found"] == 3  # 3 chunks under processed doc1 (doc2 ignored)
    assert res["valid_chunks"] == 2
    assert res["skipped_chunks"] == 1
    assert res["missing_chunks_count"] == 2
    assert res["indexed_chunks"] == 0
    assert "chk_doc_alpha_101_0" in res["missing_vector_ids"]
    assert "chk_doc_alpha_101_1" in res["missing_vector_ids"]

    # Post-condition: ChromaDB remains strictly empty
    assert count_vectors(isolated_chroma) == 0


def test_successful_migration_of_missing_vectors(
    isolated_db: Session, isolated_chroma: chromadb.PersistentClient
):
    """1. Successful migration of missing vectors when execute=True."""
    _seed_sample_documents(isolated_db)

    res = backfill_chromadb_from_sqlite(
        db=isolated_db,
        chroma_client=isolated_chroma,
        execute=True,
    )

    assert res["mode"] == "execute"
    assert res["success"] is True
    assert res["indexed_chunks"] == 2
    assert res["failed_chunks"] == 0
    assert res["verification_passed"] is True
    assert res["vector_db_total"] == 2
    assert count_vectors(isolated_chroma) == 2


def test_correct_deterministic_vector_ids(
    isolated_db: Session, isolated_chroma: chromadb.PersistentClient
):
    """2. Vectors receive deterministic IDs in the chk_{doc_id}_{chunk_index} format."""
    _seed_sample_documents(isolated_db)

    backfill_chromadb_from_sqlite(
        db=isolated_db,
        chroma_client=isolated_chroma,
        execute=True,
    )

    coll = get_chunks_collection(isolated_chroma)
    ids = coll.get()["ids"]
    assert "chk_doc_alpha_101_0" in ids
    assert "chk_doc_alpha_101_1" in ids
    assert len(ids) == 2


def test_correct_metadata(isolated_db: Session, isolated_chroma: chromadb.PersistentClient):
    """3. Vectors store correct metadata attributes."""
    _seed_sample_documents(isolated_db)

    backfill_chromadb_from_sqlite(
        db=isolated_db,
        chroma_client=isolated_chroma,
        execute=True,
    )

    coll = get_chunks_collection(isolated_chroma)
    data = coll.get(ids=["chk_doc_alpha_101_0"], include=["metadatas", "documents"])
    assert len(data["ids"]) == 1
    meta = data["metadatas"][0]
    assert meta["document_id"] == "doc_alpha_101"
    assert meta["document_name"] == "Turbine_SOP.pdf"
    assert meta["page_number"] == 1
    assert meta["chunk_index"] == 0
    assert meta["source"] == "Turbine_SOP.pdf"
    assert "lubricant pressure" in data["documents"][0]


def test_repeated_migration_is_idempotent(
    isolated_db: Session, isolated_chroma: chromadb.PersistentClient
):
    """5 & 7. Repeated migration is idempotent and does not create duplicate vectors."""
    _seed_sample_documents(isolated_db)

    # First migration
    res1 = backfill_chromadb_from_sqlite(
        db=isolated_db,
        chroma_client=isolated_chroma,
        execute=True,
    )
    assert res1["indexed_chunks"] == 2
    assert count_vectors(isolated_chroma) == 2

    # Second migration rewrites nothing when ids, text, and metadata already match
    res2 = backfill_chromadb_from_sqlite(
        db=isolated_db,
        chroma_client=isolated_chroma,
        execute=True,
    )
    assert res2["indexed_chunks"] == 0
    assert res2["failed_chunks"] == 0
    assert res2["verification_passed"] is True
    # Count remains exactly 2 (no duplicates)
    assert count_vectors(isolated_chroma) == 2


def test_empty_database(isolated_db: Session, isolated_chroma: chromadb.PersistentClient):
    """6. Handles empty database gracefully with zero errors."""
    res = backfill_chromadb_from_sqlite(
        db=isolated_db,
        chroma_client=isolated_chroma,
        execute=True,
    )
    assert res["total_chunks_found"] == 0
    assert res["valid_chunks"] == 0
    assert res["indexed_chunks"] == 0
    assert res["failed_chunks"] == 0
    assert res["verification_passed"] is True
    assert res["success"] is True


def test_orphan_vectors_preserved(
    isolated_db: Session, isolated_chroma: chromadb.PersistentClient
):
    """8. Unrelated and orphan vectors are preserved and never deleted."""
    # Seed an orphan vector into ChromaDB (like chk_test_123_0)
    coll = get_chunks_collection(isolated_chroma)
    coll.add(
        ids=["chk_test_123_0"],
        documents=["Orphan test vector passage."],
        embeddings=[[0.05] * 384],
        metadatas=[{"document_id": "test_123", "chunk_index": 0}],
    )
    assert count_vectors(isolated_chroma) == 1

    _seed_sample_documents(isolated_db)

    # Run migration with execute=True
    res = backfill_chromadb_from_sqlite(
        db=isolated_db,
        chroma_client=isolated_chroma,
        execute=True,
    )

    assert res["orphan_vector_count"] == 1
    assert "chk_test_123_0" in res["orphan_vector_ids"]
    assert res["vector_db_total"] == 3  # 2 migrated + 1 orphan preserved

    # Verify orphan vector still exists with its original text
    orphan_data = coll.get(ids=["chk_test_123_0"])
    assert len(orphan_data["ids"]) == 1
    assert orphan_data["documents"][0] == "Orphan test vector passage."


def test_missing_vector_detection_works(
    isolated_db: Session, isolated_chroma: chromadb.PersistentClient
):
    """9. Accurately detects partially migrated collections."""
    _seed_sample_documents(isolated_db)

    # Pre-insert only chunk 0
    add_chunks_to_vector_store(
        [
            {
                "document_id": "doc_alpha_101",
                "document_name": "Turbine_SOP.pdf",
                "page_number": 1,
                "chunk_index": 0,
                "text": "Inspect turbine bearing lubricant pressure every 24 hours.",
            }
        ],
        client=isolated_chroma,
    )
    assert count_vectors(isolated_chroma) == 1

    # Run audit/dry-run
    audit = verify_chromadb_alignment(db=isolated_db, chroma_client=isolated_chroma)
    assert audit["is_aligned"] is False
    assert audit["already_indexed_count"] == 1
    assert audit["missing_vector_count"] == 1
    assert audit["missing_vector_ids"] == ["chk_doc_alpha_101_1"]


def test_failed_batch_reported_accurately(
    isolated_db: Session, isolated_chroma: chromadb.PersistentClient
):
    """10. Partial failures and batch errors are tracked and reported accurately."""
    _seed_sample_documents(isolated_db)

    with patch(
        "app.services.migration.add_chunks_to_vector_store",
        side_effect=RuntimeError("Simulated ChromaDB write failure"),
    ):
        res = backfill_chromadb_from_sqlite(
            db=isolated_db,
            chroma_client=isolated_chroma,
            execute=True,
        )

    assert res["success"] is False
    assert res["indexed_chunks"] == 0
    assert res["failed_chunks"] == 2
    assert len(res["failed_batches"]) == 1
    assert res["failed_batches"][0]["batch_index"] == 0
    assert "Simulated ChromaDB write failure" in res["failed_batches"][0]["error"]
    assert res["verification_passed"] is False


def test_verification_detects_missing_or_unexpected_ids(
    isolated_db: Session, isolated_chroma: chromadb.PersistentClient
):
    """11. verify_chromadb_alignment correctly detects alignment vs misalignment."""
    _seed_sample_documents(isolated_db)

    # Before migration: misaligned
    audit_pre = verify_chromadb_alignment(db=isolated_db, chroma_client=isolated_chroma)
    assert audit_pre["is_aligned"] is False
    assert len(audit_pre["missing_vector_ids"]) == 2

    # Perform migration
    backfill_chromadb_from_sqlite(
        db=isolated_db,
        chroma_client=isolated_chroma,
        execute=True,
    )

    # After migration: aligned
    audit_post = verify_chromadb_alignment(db=isolated_db, chroma_client=isolated_chroma)
    assert audit_post["is_aligned"] is True
    assert len(audit_post["missing_vector_ids"]) == 0


def test_other_documents_and_vectors_unaffected(
    isolated_db: Session, isolated_chroma: chromadb.PersistentClient
):
    """12. Migration never modifies or purges vectors belonging to other documents."""
    # Pre-seed vectors for an external document in ChromaDB
    add_chunks_to_vector_store(
        [
            {
                "document_id": "doc_external_777",
                "document_name": "External_Manual.pdf",
                "page_number": 5,
                "chunk_index": 0,
                "text": "External document chunk that should be untouched.",
            }
        ],
        client=isolated_chroma,
    )
    assert count_vectors(isolated_chroma) == 1

    _seed_sample_documents(isolated_db)

    # Backfill doc_alpha_101
    res = backfill_chromadb_from_sqlite(
        db=isolated_db,
        chroma_client=isolated_chroma,
        execute=True,
    )

    assert res["success"] is True
    assert count_vectors(isolated_chroma) == 3

    coll = get_chunks_collection(isolated_chroma)
    external_data = coll.get(ids=["chk_doc_external_777_0"])
    assert len(external_data["ids"]) == 1
    assert "External document chunk" in external_data["documents"][0]


def _collection_names(client: chromadb.PersistentClient) -> set[str]:
    return {item.name for item in client.list_collections()}


def _sqlite_snapshot(db: Session) -> tuple[list[tuple], list[tuple]]:
    documents = [
        (
            doc.id,
            doc.owner_id,
            doc.original_filename,
            doc.status,
            doc.stored_path,
            doc.file_ext,
            doc.sha256,
            doc.error_message,
        )
        for doc in db.query(SafetyDocument).order_by(SafetyDocument.id).all()
    ]
    chunks = [
        (chunk.id, chunk.document_id, chunk.chunk_index, chunk.page_number, chunk.text, chunk.embedding)
        for chunk in db.query(DocumentChunk).order_by(DocumentChunk.document_id, DocumentChunk.chunk_index).all()
    ]
    return documents, chunks


def _replace_stored_vector(
    collection,
    vector_id: str,
    *,
    document: str | None = None,
    metadata: dict | None = None,
) -> None:
    current = collection.get(
        ids=[vector_id],
        include=["documents", "metadatas", "embeddings"],
    )
    embeddings = []
    for row in current["embeddings"]:
        if hasattr(row, "tolist"):
            row = row.tolist()
        embeddings.append(list(row))
    documents = [document] if document is not None else list(current["documents"])
    metadatas = [metadata] if metadata is not None else [dict(current["metadatas"][0])]
    collection.upsert(
        ids=[vector_id],
        documents=documents,
        metadatas=metadatas,
        embeddings=embeddings,
    )


def test_verify_does_not_create_missing_collection(
    isolated_db: Session, isolated_chroma: chromadb.PersistentClient
):
    _seed_sample_documents(isolated_db)
    assert COLLECTION_NAME not in _collection_names(isolated_chroma)

    audit = verify_chromadb_alignment(db=isolated_db, chroma_client=isolated_chroma)

    assert COLLECTION_NAME not in _collection_names(isolated_chroma)
    assert audit["vector_db_total"] == 0
    assert audit["missing_vector_count"] == 2
    assert audit["missing_vector_ids"] == ["chk_doc_alpha_101_0", "chk_doc_alpha_101_1"]
    assert audit["is_aligned"] is False


def test_verify_does_not_create_missing_chroma_directory(
    isolated_db: Session, tmp_path: Path
):
    missing_dir = tmp_path / "missing_chroma_dir"
    _seed_sample_documents(isolated_db)

    with patch("app.services.migration.CHROMA_DIR", missing_dir), patch(
        "app.services.migration.get_chroma_client"
    ) as mock_client:
        audit = verify_chromadb_alignment(db=isolated_db, chroma_client=None)

    mock_client.assert_not_called()
    assert not missing_dir.exists()
    assert audit["vector_db_total"] == 0
    assert audit["orphan_vector_count"] == 0
    assert audit["missing_vector_ids"] == ["chk_doc_alpha_101_0", "chk_doc_alpha_101_1"]


def test_second_execution_performs_zero_writes(
    isolated_db: Session, isolated_chroma: chromadb.PersistentClient
):
    _seed_sample_documents(isolated_db)
    first = backfill_chromadb_from_sqlite(
        db=isolated_db,
        chroma_client=isolated_chroma,
        execute=True,
    )
    assert first["indexed_chunks"] == 2

    with patch("app.services.migration.add_chunks_to_vector_store") as mock_add:
        second = backfill_chromadb_from_sqlite(
            db=isolated_db,
            chroma_client=isolated_chroma,
            execute=True,
        )

    mock_add.assert_not_called()
    assert second["indexed_chunks"] == 0
    assert second["batches_processed"] == 0
    assert second["verification_passed"] is True
    assert second["success"] is True
    assert count_vectors(isolated_chroma) == 2


def test_incorrect_stored_text_is_detected(
    isolated_db: Session, isolated_chroma: chromadb.PersistentClient
):
    _seed_sample_documents(isolated_db)
    backfill_chromadb_from_sqlite(
        db=isolated_db,
        chroma_client=isolated_chroma,
        execute=True,
    )
    collection = get_chunks_collection(isolated_chroma)
    _replace_stored_vector(
        collection,
        "chk_doc_alpha_101_0",
        document="This stored passage does not match SQLite.",
    )

    audit = verify_chromadb_alignment(db=isolated_db, chroma_client=isolated_chroma)

    assert audit["is_aligned"] is False
    assert audit["mismatched_vector_ids"] == ["chk_doc_alpha_101_0"]
    assert audit["missing_vector_count"] == 0
    assert audit["already_indexed_count"] == 1


def test_incorrect_metadata_is_detected(
    isolated_db: Session, isolated_chroma: chromadb.PersistentClient
):
    _seed_sample_documents(isolated_db)
    backfill_chromadb_from_sqlite(
        db=isolated_db,
        chroma_client=isolated_chroma,
        execute=True,
    )
    collection = get_chunks_collection(isolated_chroma)
    current = collection.get(ids=["chk_doc_alpha_101_1"], include=["metadatas", "documents"])
    metadata = dict(current["metadatas"][0])
    metadata["page_number"] = 99
    metadata["source"] = "Wrong_Source.pdf"
    _replace_stored_vector(collection, "chk_doc_alpha_101_1", metadata=metadata)

    audit = verify_chromadb_alignment(db=isolated_db, chroma_client=isolated_chroma)

    assert audit["is_aligned"] is False
    assert audit["mismatched_vector_ids"] == ["chk_doc_alpha_101_1"]
    assert audit["already_indexed_count"] == 1
    assert audit["missing_vector_ids"] == []


def test_only_missing_or_mismatched_vectors_are_rewritten(
    isolated_db: Session, isolated_chroma: chromadb.PersistentClient
):
    _seed_sample_documents(isolated_db)
    isolated_db.add(
        DocumentChunk(
            document_id="doc_alpha_101",
            chunk_index=3,
            page_number=4,
            text="Third processed chunk that starts out missing from ChromaDB.",
        )
    )
    isolated_db.commit()
    add_chunks_to_vector_store(
        [
            {
                "document_id": "doc_alpha_101",
                "document_name": "Turbine_SOP.pdf",
                "page_number": 1,
                "chunk_index": 0,
                "text": "Inspect turbine bearing lubricant pressure every 24 hours.",
            },
            {
                "document_id": "doc_alpha_101",
                "document_name": "Turbine_SOP.pdf",
                "page_number": 2,
                "chunk_index": 1,
                "text": "Emergency turbine shutdown procedure: pull isolation lever.",
            },
        ],
        client=isolated_chroma,
    )
    collection = get_chunks_collection(isolated_chroma)
    _replace_stored_vector(
        collection,
        "chk_doc_alpha_101_1",
        document="Stale shutdown text that must be rewritten.",
    )

    written_ids: list[list[str]] = []
    real_add = add_chunks_to_vector_store

    def _spy(chunks, client=None):
        written_ids.append([chunk["id"] for chunk in chunks])
        return real_add(chunks, client=client)

    with patch("app.services.migration.add_chunks_to_vector_store", side_effect=_spy):
        result = backfill_chromadb_from_sqlite(
            db=isolated_db,
            chroma_client=isolated_chroma,
            execute=True,
        )

    assert written_ids == [["chk_doc_alpha_101_1", "chk_doc_alpha_101_3"]]
    assert result["indexed_chunks"] == 2
    assert result["verification_passed"] is True
    stored = collection.get(ids=["chk_doc_alpha_101_0"], include=["documents"])
    assert "lubricant pressure" in stored["documents"][0]


@pytest.mark.parametrize("batch_size", [0, -1])
@pytest.mark.parametrize("execute", [False, True])
def test_batch_size_zero_and_negative_are_rejected(
    isolated_db: Session,
    isolated_chroma: chromadb.PersistentClient,
    batch_size: int,
    execute: bool,
):
    _seed_sample_documents(isolated_db)
    before = _sqlite_snapshot(isolated_db)

    with pytest.raises(ValueError):
        backfill_chromadb_from_sqlite(
            db=isolated_db,
            chroma_client=isolated_chroma,
            execute=execute,
            batch_size=batch_size,
        )

    assert COLLECTION_NAME not in _collection_names(isolated_chroma)
    assert _sqlite_snapshot(isolated_db) == before


def test_pagination_works_across_multiple_pages(
    isolated_db: Session,
    isolated_chroma: chromadb.PersistentClient,
    monkeypatch: pytest.MonkeyPatch,
):
    user = User(
        id=1,
        email="pages@aegis.com",
        password_hash="dummy_hash",
        full_name="Page Officer",
    )
    isolated_db.add(user)
    isolated_db.add(
        SafetyDocument(
            id="doc_pages",
            owner_id=1,
            original_filename="Paged_SOP.pdf",
            status="processed",
            stored_path="/tmp/paged.pdf",
            file_ext=".pdf",
            sha256="sha256_paged",
        )
    )
    chunk_payload = []
    for index in range(5):
        text = f"Paged safety chunk number {index}."
        isolated_db.add(
            DocumentChunk(
                document_id="doc_pages",
                chunk_index=index,
                page_number=index + 1,
                text=text,
            )
        )
        chunk_payload.append(
            {
                "document_id": "doc_pages",
                "document_name": "Paged_SOP.pdf",
                "page_number": index + 1,
                "chunk_index": index,
                "text": text,
            }
        )
    isolated_db.commit()
    add_chunks_to_vector_store(chunk_payload, client=isolated_chroma)
    monkeypatch.setattr("app.services.migration.VECTOR_PAGE_SIZE", 2)

    audit = verify_chromadb_alignment(db=isolated_db, chroma_client=isolated_chroma)

    assert audit["already_indexed_count"] == 5
    assert audit["missing_vector_count"] == 0
    assert audit["mismatched_vector_count"] == 0
    assert audit["is_aligned"] is True
    assert audit["vector_db_total"] == 5


def test_orphan_vectors_remain_untouched_when_expected_vector_is_rewritten(
    isolated_db: Session, isolated_chroma: chromadb.PersistentClient
):
    collection = get_chunks_collection(isolated_chroma)
    orphan_meta = {"document_id": "test_123", "chunk_index": 0, "source": "orphan"}
    collection.add(
        ids=["chk_test_123_0"],
        documents=["Orphan test vector passage."],
        embeddings=[[0.05] * 384],
        metadatas=[orphan_meta],
    )
    _seed_sample_documents(isolated_db)
    backfill_chromadb_from_sqlite(
        db=isolated_db,
        chroma_client=isolated_chroma,
        execute=True,
    )
    _replace_stored_vector(
        collection,
        "chk_doc_alpha_101_0",
        document="Temporary mismatched passage.",
    )

    result = backfill_chromadb_from_sqlite(
        db=isolated_db,
        chroma_client=isolated_chroma,
        execute=True,
    )

    orphan = collection.get(ids=["chk_test_123_0"], include=["documents", "metadatas"])
    assert result["orphan_vector_ids"] == ["chk_test_123_0"]
    assert orphan["ids"] == ["chk_test_123_0"]
    assert orphan["documents"][0] == "Orphan test vector passage."
    assert orphan["metadatas"][0]["document_id"] == "test_123"
    assert orphan["metadatas"][0]["source"] == "orphan"
    assert count_vectors(isolated_chroma) == 3


def test_failed_documents_are_never_migrated(
    isolated_db: Session, isolated_chroma: chromadb.PersistentClient
):
    _seed_sample_documents(isolated_db)

    result = backfill_chromadb_from_sqlite(
        db=isolated_db,
        chroma_client=isolated_chroma,
        execute=True,
    )
    audit = verify_chromadb_alignment(db=isolated_db, chroma_client=isolated_chroma)
    stored_ids = get_chunks_collection(isolated_chroma).get()["ids"]

    assert result["success"] is True
    assert "chk_doc_failed_999_0" not in stored_ids
    assert "chk_doc_failed_999_0" not in audit["missing_vector_ids"]
    assert all(chunk["document_id"] != "doc_failed_999" for chunk in audit["expected_chunks"])
    assert result["valid_chunks"] == 2


def test_sqlite_records_remain_unchanged_after_execution(
    isolated_db: Session, isolated_chroma: chromadb.PersistentClient
):
    _seed_sample_documents(isolated_db)
    before = _sqlite_snapshot(isolated_db)

    result = backfill_chromadb_from_sqlite(
        db=isolated_db,
        chroma_client=isolated_chroma,
        execute=True,
    )

    isolated_db.expire_all()
    assert result["success"] is True
    assert _sqlite_snapshot(isolated_db) == before


def test_cli_verify_only_returns_nonzero_when_misaligned(
    isolated_db: Session, isolated_chroma: chromadb.PersistentClient
):
    _seed_sample_documents(isolated_db)

    code = main(["--verify-only"], db=isolated_db, chroma_client=isolated_chroma)

    assert code != 0
    assert COLLECTION_NAME not in _collection_names(isolated_chroma)


def test_cli_dry_run_does_not_write_vectors(
    isolated_db: Session, isolated_chroma: chromadb.PersistentClient
):
    _seed_sample_documents(isolated_db)

    code = main([], db=isolated_db, chroma_client=isolated_chroma)

    assert code == 0
    assert COLLECTION_NAME not in _collection_names(isolated_chroma)
