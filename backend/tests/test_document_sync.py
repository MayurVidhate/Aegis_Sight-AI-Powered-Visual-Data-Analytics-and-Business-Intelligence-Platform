from __future__ import annotations

import io
from pathlib import Path
from typing import Any
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import DocumentChunk, DocumentPage, SafetyDocument
from app.routers.documents import process_document_pipeline
from app.services.vector_store import (
    add_chunks_to_vector_store,
    build_chunk_vector_id,
    count_vectors,
    delete_document_vectors,
    get_chunk_by_id,
    get_chunks_collection,
    query_vector_store,
    sync_document_vectors,
)


def _auth_token(client: TestClient, email: str = "sync.officer@aegis.com") -> str:
    res = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "Password1234",
            "full_name": "Sync Safety Officer",
        },
    )
    if res.status_code == 201:
        return res.json()["access_token"]
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": "Password1234"},
    )
    return login.json()["access_token"]


# ==============================================================================
# 1. UNIT & SERVICE LEVEL SYNCHRONIZATION TESTS
# ==============================================================================


def test_sync_document_vectors_creates_deterministic_ids_and_metadata():
    """
    Verify that sync_document_vectors embeds chunks with deterministic IDs
    and preserves all required metadata fields.
    """
    doc_id = "doc_sync_001"
    chunks = [
        {
            "document_id": doc_id,
            "document_name": "Turbine Safety Guide.pdf",
            "page_number": 1,
            "chunk_index": 0,
            "text": "Inspect turbine rotor bearings for lubrication every 40 hours.",
        },
        {
            "document_id": doc_id,
            "document_name": "Turbine Safety Guide.pdf",
            "page_number": 2,
            "chunk_index": 1,
            "text": "Lockout and tagout all 480V turbine electrical breakers prior to servicing.",
        },
    ]

    added = sync_document_vectors(doc_id, chunks)
    assert added == 2

    # Check deterministic vector IDs
    id_0 = build_chunk_vector_id(doc_id, 0)
    id_1 = build_chunk_vector_id(doc_id, 1)
    assert id_0 == "chk_doc_sync_001_0"
    assert id_1 == "chk_doc_sync_001_1"

    chunk_0 = get_chunk_by_id(id_0)
    assert chunk_0 is not None
    assert chunk_0["document_id"] == doc_id
    assert chunk_0["document_name"] == "Turbine Safety Guide.pdf"
    assert chunk_0["page_number"] == 1
    assert chunk_0["chunk_index"] == 0
    assert "lubrication every 40 hours" in chunk_0["passage"]

    chunk_1 = get_chunk_by_id(id_1)
    assert chunk_1 is not None
    assert chunk_1["document_id"] == doc_id
    assert chunk_1["page_number"] == 2
    assert chunk_1["chunk_index"] == 1
    assert "Lockout and tagout" in chunk_1["passage"]


def test_sync_document_vectors_reprocessing_updates_and_purges_obsolete_chunks():
    """
    Verify that reprocessing a document with fewer chunks purges obsolete higher-index
    vectors while leaving other documents completely untouched.
    """
    doc_target = "doc_target_reprocess"
    doc_other = "doc_other_untouched"

    # Seed target document with 3 chunks
    target_chunks_v1 = [
        {
            "document_id": doc_target,
            "document_name": "Target Doc",
            "page_number": 1,
            "chunk_index": 0,
            "text": "Target version 1 chunk 0",
        },
        {
            "document_id": doc_target,
            "document_name": "Target Doc",
            "page_number": 1,
            "chunk_index": 1,
            "text": "Target version 1 chunk 1",
        },
        {
            "document_id": doc_target,
            "document_name": "Target Doc",
            "page_number": 2,
            "chunk_index": 2,
            "text": "Target version 1 chunk 2",
        },
    ]
    sync_document_vectors(doc_target, target_chunks_v1)

    # Seed other document with 2 chunks
    other_chunks = [
        {
            "document_id": doc_other,
            "document_name": "Other Doc",
            "page_number": 1,
            "chunk_index": 0,
            "text": "Other document chunk 0",
        },
        {
            "document_id": doc_other,
            "document_name": "Other Doc",
            "page_number": 2,
            "chunk_index": 1,
            "text": "Other document chunk 1",
        },
    ]
    sync_document_vectors(doc_other, other_chunks)

    assert count_vectors() == 5

    # Reprocess doc_target with only 1 updated chunk
    target_chunks_v2 = [
        {
            "document_id": doc_target,
            "document_name": "Target Doc",
            "page_number": 1,
            "chunk_index": 0,
            "text": "Target version 2 revised chunk 0",
        },
    ]
    sync_document_vectors(doc_target, target_chunks_v2)

    # Target document must now only have chunk 0 with new text
    c0 = get_chunk_by_id(f"chk_{doc_target}_0")
    assert c0 is not None
    assert "version 2 revised" in c0["passage"]

    # Obsolete chunks 1 and 2 must have been purged
    assert get_chunk_by_id(f"chk_{doc_target}_1") is None
    assert get_chunk_by_id(f"chk_{doc_target}_2") is None

    # Other document chunks must be completely intact
    assert get_chunk_by_id(f"chk_{doc_other}_0") is not None
    assert get_chunk_by_id(f"chk_{doc_other}_1") is not None

    # Total vectors in store must now be 1 (target) + 2 (other) = 3
    assert count_vectors() == 3


def test_delete_document_vectors_removes_only_target_document():
    """
    Verify delete_document_vectors removes all vectors for the specified document
    without affecting vectors of any other document.
    """
    doc_del = "doc_to_delete"
    doc_keep = "doc_to_keep"

    sync_document_vectors(
        doc_del,
        [
            {"document_id": doc_del, "document_name": "Del", "page_number": 1, "chunk_index": 0, "text": "Del text 0"},
            {"document_id": doc_del, "document_name": "Del", "page_number": 1, "chunk_index": 1, "text": "Del text 1"},
        ],
    )
    sync_document_vectors(
        doc_keep,
        [
            {"document_id": doc_keep, "document_name": "Keep", "page_number": 1, "chunk_index": 0, "text": "Keep text 0"},
        ],
    )

    assert count_vectors() == 3

    deleted_count = delete_document_vectors(doc_del)
    assert deleted_count == 2

    # Target vectors must be gone
    assert get_chunk_by_id(f"chk_{doc_del}_0") is None
    assert get_chunk_by_id(f"chk_{doc_del}_1") is None

    # Keep vectors must remain
    assert get_chunk_by_id(f"chk_{doc_keep}_0") is not None
    assert count_vectors() == 1


def test_delete_document_vectors_nonexistent_is_safe_noop():
    """
    Verify deleting vectors for a non-existent document ID returns 0 and does not error.
    """
    res = delete_document_vectors("non_existent_doc_id_999")
    assert res == 0

    res_empty = delete_document_vectors("")
    assert res_empty == 0


def test_sync_document_vectors_empty_chunks_clears_document_vectors():
    """
    Verify sync_document_vectors with empty chunks list clears previous vectors and returns 0.
    """
    doc_id = "doc_clear_me"
    sync_document_vectors(
        doc_id,
        [{"document_id": doc_id, "document_name": "Doc", "page_number": 1, "chunk_index": 0, "text": "Temp text"}],
    )
    assert count_vectors() == 1

    cleared = sync_document_vectors(doc_id, [])
    assert cleared == 0
    assert count_vectors() == 0


def test_sync_document_vectors_empty_id_raises_value_error():
    with pytest.raises(ValueError, match="document_id must not be empty"):
        sync_document_vectors("", [{"document_id": "", "text": "Test"}])


# ==============================================================================
# 2. END-TO-END PIPELINE & LIFECYCLE SYNCHRONIZATION TESTS
# ==============================================================================


def test_pipeline_ingestion_creates_vectors_e2e(client: TestClient, db_session: Session):
    """
    Upload and process a document end-to-end:
    - Text is extracted and chunked in SQLite.
    - Vectors are embedded and stored in ChromaDB with deterministic IDs.
    - Retrieval query finds the vectorized chunk.
    """
    token = _auth_token(client, "e2e_ingest@aegis.com")
    headers = {"Authorization": f"Bearer {token}"}

    txt_content = (
        "CONFINED SPACE ENTRY PROCEDURE\n"
        "A valid permit is mandatory before entering any confined vessel or tank.\n"
        "Atmospheric monitoring for oxygen deficiency and toxic gases must be conducted continuously.\n"
        "A standby safety observer must remain stationed outside at all times.\n"
    ).encode("utf-8")

    upload_res = client.post(
        "/api/documents/upload",
        headers=headers,
        files=[("files", ("confined_space_sop.txt", txt_content, "text/plain"))],
    )
    assert upload_res.status_code == 201
    doc_data = upload_res.json()[0]
    doc_id = doc_data["id"]

    # Execute processing pipeline
    process_document_pipeline(doc_id)

    # 1. Verify SQLite records
    doc = db_session.get(SafetyDocument, doc_id)
    assert doc is not None
    assert doc.status == "processed"
    assert doc.error_message is None

    chunks_in_db = db_session.query(DocumentChunk).filter(DocumentChunk.document_id == doc_id).all()
    assert len(chunks_in_db) >= 1

    # 2. Verify ChromaDB vector records
    expected_vector_id = f"chk_{doc_id}_0"
    v_chunk = get_chunk_by_id(expected_vector_id, organization_id=doc.organization_id)
    assert v_chunk is not None
    assert v_chunk["document_id"] == doc_id
    assert v_chunk["document_name"] == "confined_space_sop.txt"
    assert "Confined space entry" in v_chunk["passage"] or "confined" in v_chunk["passage"].lower()

    # 3. Dense search retrieval matches
    hits = query_vector_store(
        "What are the atmospheric monitoring requirements in confined spaces?",
        organization_id=doc.organization_id,
    )
    assert len(hits) > 0
    hit_ids = [h["id"] for h in hits]
    assert expected_vector_id in hit_ids


def test_pipeline_reprocess_purges_obsolete_chunks_e2e(client: TestClient, db_session: Session):
    """
    Reprocessing an updated file that results in fewer chunks purges the old higher-index
    vectors from ChromaDB while updating chunk 0.
    """
    token = _auth_token(client, "reprocess_e2e@aegis.com")
    headers = {"Authorization": f"Bearer {token}"}

    # Version 1 has multiple long paragraphs yielding multiple chunks
    v1_text = (
        "SECTION 1: HAZARDOUS CHEMICAL STORAGE AND CONTAINMENT PROTOCOLS\n"
        "All flammable solvents and volatile organic compounds must be stored in UL-listed fire-resistant safety cabinets equipped with approved flame arrestor vents. Incompatible chemicals such as concentrated acids and strong organic bases must be segregated with dedicated secondary containment basins capable of holding 110 percent of the largest container volume. Storage areas must be kept clean, dry, well-ventilated, and clearly marked with appropriate hazard diamonds.\n\n"
        "SECTION 2: EMERGENCY EYEWASH STATION AND SAFETY SHOWER INSPECTIONS\n"
        "Emergency eyewash stations and overhead safety showers must be inspected and flushed weekly for at least three full minutes to remove sediment and microbial growth. The inspection log tag attached to each station must be signed and dated immediately following the verification test. The pathway leading to every emergency wash fixture must remain completely unobstructed by pallets, equipment, or trash at all times.\n\n"
        "SECTION 3: HAZARDOUS WASTE DISPOSAL AND SPILL RESPONSE PROCEDURES\n"
        "Chemical waste collection containers must be clearly labeled with EPA hazard codes and kept securely sealed except when actively receiving waste transfers. In the event of a hazardous liquid spill exceeding five liters, immediately evacuate non-essential personnel from Zone B and contact the environmental safety coordinator. Certified spill response team members must wear Level B protective equipment before attempting neutralization or absorbent containment.\n"
    ).encode("utf-8")

    upload_res = client.post(
        "/api/documents/upload",
        headers=headers,
        files=[("files", ("hazmat_manual.txt", v1_text, "text/plain"))],
    )
    assert upload_res.status_code == 201
    doc_id = upload_res.json()[0]["id"]

    process_document_pipeline(doc_id)

    db_session.expire_all()
    v1_chunks = db_session.query(DocumentChunk).filter(DocumentChunk.document_id == doc_id).all()
    v1_chunk_count = len(v1_chunks)
    assert v1_chunk_count >= 2

    doc_v1 = db_session.get(SafetyDocument, doc_id)
    assert doc_v1 is not None
    org_id = doc_v1.organization_id

    # Verify vector store has all v1 chunks
    for idx in range(v1_chunk_count):
        assert get_chunk_by_id(f"chk_{doc_id}_{idx}", organization_id=org_id) is not None

    # Now rewrite the stored file on disk to a tiny 1-line file yielding only 1 chunk
    doc = db_session.get(SafetyDocument, doc_id)
    assert doc is not None
    Path(doc.stored_path).write_text("Condensed single-rule hazmat policy: Keep solvents stored in safety cabinets.")

    # Call reprocess endpoint
    reproc_res = client.post(f"/api/documents/{doc_id}/reprocess", headers=headers)
    assert reproc_res.status_code == 200

    # Run processing pipeline
    process_document_pipeline(doc_id)

    db_session.expire_all()
    doc_after = db_session.get(SafetyDocument, doc_id)
    assert doc_after.status == "processed"

    v2_chunks = db_session.query(DocumentChunk).filter(DocumentChunk.document_id == doc_id).all()
    assert len(v2_chunks) == 1

    # Chunk 0 updated
    c0 = get_chunk_by_id(f"chk_{doc_id}_0", organization_id=org_id)
    assert c0 is not None
    assert "Condensed single-rule" in c0["passage"]

    # Obsolete higher chunks purged
    for idx in range(1, v1_chunk_count):
        assert get_chunk_by_id(f"chk_{doc_id}_{idx}", organization_id=org_id) is None


def test_pipeline_delete_removes_vectors_and_leaves_others_intact(client: TestClient, db_session: Session):
    """
    Deleting a document via DELETE /api/documents/{id}:
    - Removes stored file on disk.
    - Removes SQLite record and chunks.
    - Removes only that document's vectors from ChromaDB.
    - Leaves second document completely intact in SQLite and ChromaDB.
    """
    token = _auth_token(client, "delete_e2e@aegis.com")
    headers = {"Authorization": f"Bearer {token}"}

    upload_res = client.post(
        "/api/documents/upload",
        headers=headers,
        files=[
            ("files", ("doc_alpha.txt", b"Alpha document safety procedures for welding operations.", "text/plain")),
            ("files", ("doc_beta.txt", b"Beta document safety procedures for crane rigging operations.", "text/plain")),
        ],
    )
    assert upload_res.status_code == 201
    docs = upload_res.json()
    alpha_id = docs[0]["id"]
    beta_id = docs[1]["id"]

    process_document_pipeline(alpha_id)
    process_document_pipeline(beta_id)

    alpha_doc = db_session.get(SafetyDocument, alpha_id)
    assert alpha_doc is not None
    org_id = alpha_doc.organization_id

    # Verify both have vectors
    assert get_chunk_by_id(f"chk_{alpha_id}_0", organization_id=org_id) is not None
    assert get_chunk_by_id(f"chk_{beta_id}_0", organization_id=org_id) is not None

    # Delete alpha document
    del_res = client.delete(f"/api/documents/{alpha_id}", headers=headers)
    assert del_res.status_code == 200

    # Verify alpha vectors are purged
    assert get_chunk_by_id(f"chk_{alpha_id}_0", organization_id=org_id) is None

    # Verify beta vectors remain intact
    assert get_chunk_by_id(f"chk_{beta_id}_0", organization_id=org_id) is not None

    # Verify SQLite state
    db_session.expire_all()
    assert db_session.get(SafetyDocument, alpha_id) is None
    assert db_session.get(SafetyDocument, beta_id) is not None


# ==============================================================================
# 3. ERROR HANDLING & RESILIENCE TESTS
# ==============================================================================


def test_pipeline_embedding_failure_rolls_back_and_marks_failed(client: TestClient, db_session: Session):
    """
    If the embedding service raises an exception during ingestion:
    - The pipeline rolls back uncommitted SQLite chunks.
    - Cleans up any partial Chroma vectors.
    - Marks document status = 'failed' in SQLite with error_message.
    - SQLite remains authoritative.
    """
    token = _auth_token(client, "embed_fail@aegis.com")
    headers = {"Authorization": f"Bearer {token}"}

    with patch(
        "app.services.vector_store.generate_embeddings_batch",
        side_effect=RuntimeError("Offline embedding model execution failed: simulated tensor error"),
    ):
        upload_res = client.post(
            "/api/documents/upload",
            headers=headers,
            files=[("files", ("fail_embed.txt", b"Safety content for embedding failure simulation.", "text/plain"))],
        )
    assert upload_res.status_code == 201
    doc_id = upload_res.json()[0]["id"]

    db_session.expire_all()
    doc = db_session.get(SafetyDocument, doc_id)
    assert doc is not None
    assert doc.status == "failed"
    assert "Offline embedding model execution failed" in (doc.error_message or "")

    # SQLite chunks rolled back
    chunks = db_session.query(DocumentChunk).filter(DocumentChunk.document_id == doc_id).all()
    assert len(chunks) == 0

    # ChromaDB has no dangling vectors for this document
    assert get_chunk_by_id(f"chk_{doc_id}_0") is None


def test_pipeline_chromadb_storage_failure_rolls_back_and_marks_failed(client: TestClient, db_session: Session):
    """
    If ChromaDB storage throws an exception:
    - Document status is updated to 'failed' in SQLite.
    - Uncommitted changes in SQLite are rolled back.
    - Vector store is left clean without dangling records.
    """
    token = _auth_token(client, "chroma_fail@aegis.com")
    headers = {"Authorization": f"Bearer {token}"}

    with patch(
        "app.services.vector_store.get_chunks_collection",
        side_effect=RuntimeError("ChromaDB connection refused: disk I/O failure"),
    ):
        upload_res = client.post(
            "/api/documents/upload",
            headers=headers,
            files=[("files", ("fail_chroma.txt", b"Safety content for ChromaDB failure simulation.", "text/plain"))],
        )
    assert upload_res.status_code == 201
    doc_id = upload_res.json()[0]["id"]

    db_session.expire_all()
    doc = db_session.get(SafetyDocument, doc_id)
    assert doc is not None
    assert doc.status == "failed"
    assert "ChromaDB connection refused" in (doc.error_message or "")

    # SQLite chunks rolled back
    chunks = db_session.query(DocumentChunk).filter(DocumentChunk.document_id == doc_id).all()
    assert len(chunks) == 0


def test_document_upload_is_isolated_to_temp_directory(
    client: TestClient, db_session: Session, isolate_documents_dir: Path
):
    """
    Verify that document uploads during tests write to the isolated temporary directory
    and never write to production backend/data/documents.
    """
    from app.config import DATA_DIR
    prod_docs_dir = DATA_DIR / "documents"

    token = _auth_token(client, "isolation_check@aegis.com")
    headers = {"Authorization": f"Bearer {token}"}

    upload_res = client.post(
        "/api/documents/upload",
        headers=headers,
        files=[("files", ("isolated_test_doc.txt", b"Isolation verification payload.", "text/plain"))],
    )
    assert upload_res.status_code == 201
    doc_id = upload_res.json()[0]["id"]

    db_session.expire_all()
    doc = db_session.get(SafetyDocument, doc_id)
    assert doc is not None

    stored_file = Path(doc.stored_path)
    # 1. Stored file MUST be within an organization subfolder inside the isolated temporary directory
    assert stored_file.resolve().is_relative_to(isolate_documents_dir.resolve())
    assert stored_file.is_file()

    # 2. Stored file MUST NOT exist in the production documents directory
    prod_file = prod_docs_dir / stored_file.name
    assert not prod_file.exists()

    # 3. Clean deletion from isolated temp directory
    del_res = client.delete(f"/api/documents/{doc_id}", headers=headers)
    assert del_res.status_code == 200
    assert not stored_file.exists()
