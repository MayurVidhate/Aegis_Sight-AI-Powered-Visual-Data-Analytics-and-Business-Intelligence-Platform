from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import DocumentChunk, SafetyDocument, User
from app.routers.documents import process_document_pipeline
from app.security import create_access_token, hash_password
from app.services.vector_store import (
    add_chunks_to_vector_store,
    count_vectors,
    delete_document_vectors,
    get_chunk_by_id,
    get_chunks_collection,
    get_document_vector_ids,
    reconcile_document_vectors,
    scan_orphan_vectors,
    verify_document_vectors_deleted,
)


def _auth_token(client: TestClient, email: str = "safety_del@aegis.com") -> str:
    res = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "Password1234",
            "full_name": "Deletion Safety Officer",
        },
    )
    if res.status_code == 201:
        return res.json()["access_token"]
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": "Password1234"},
    )
    return login.json()["access_token"]


def _upload_and_process(
    client: TestClient,
    token: str,
    filename: str = "safety_manual.txt",
    content: bytes = b"Hard hats must be worn at all construction sites.\nEye protection required near grinding tools.",
) -> str:
    headers = {"Authorization": f"Bearer {token}"}
    upload_res = client.post(
        "/api/documents/upload",
        headers=headers,
        files=[("files", (filename, content, "text/plain"))],
    )
    assert upload_res.status_code == 201
    doc_id = upload_res.json()[0]["id"]
    process_document_pipeline(doc_id)
    return doc_id


# ==============================================================================
# SECTION 4 FAILURE CASE TESTS
# ==============================================================================


def test_chromadb_deletion_fails_before_any_vectors_removed(
    client: TestClient, db_session: Session
):
    """
    Scenario: ChromaDB deletion fails before any vectors are removed.
    - Physical file must NOT be deleted.
    - SQLite document record must NOT be deleted.
    - Document status is updated to 'deletion_failed' with error message.
    - Document ID is preserved and recovery info intact.
    - Failed deletion can be retried and succeeds once ChromaDB is healthy.
    """
    token = _auth_token(client, "fail_before@aegis.com")
    headers = {"Authorization": f"Bearer {token}"}
    doc_id = _upload_and_process(client, token, "fail_before.txt")

    db_session.expire_all()
    doc = db_session.get(SafetyDocument, doc_id)
    assert doc is not None
    org_id = doc.organization_id
    stored_path = Path(doc.stored_path)
    assert stored_path.is_file()
    assert len(get_document_vector_ids(doc_id, organization_id=org_id)) >= 1

    # Simulate ChromaDB failure before any vectors are removed
    with patch(
        "app.routers.documents.delete_document_vectors",
        side_effect=RuntimeError("ChromaDB connection refused: disk I/O timeout"),
    ):
        del_res = client.delete(f"/api/documents/{doc_id}", headers=headers)
        assert del_res.status_code == 500
        assert "ChromaDB" in del_res.json()["detail"] or "vector" in del_res.json()["detail"].lower()

    # Verify recovery state in SQLite
    db_session.expire_all()
    doc_after = db_session.get(SafetyDocument, doc_id)
    assert doc_after is not None
    assert doc_after.status == "deletion_failed"
    assert "ChromaDB connection refused" in (doc_after.error_message or "")

    # Physical file and ChromaDB vectors MUST still be intact
    assert stored_path.is_file()
    assert len(get_document_vector_ids(doc_id, organization_id=org_id)) >= 1

    # RETRY: Call deletion again without the mock
    retry_res = client.delete(f"/api/documents/{doc_id}", headers=headers)
    assert retry_res.status_code == 200
    assert retry_res.json() == {"status": "deleted", "id": doc_id}

    # Verify complete deletion
    db_session.expire_all()
    assert db_session.get(SafetyDocument, doc_id) is None
    assert not stored_path.exists()
    assert verify_document_vectors_deleted(doc_id, organization_id=org_id)


def test_chromadb_deletion_partially_succeeds_and_then_fails(
    client: TestClient, db_session: Session
):
    """
    Scenario: ChromaDB deletion partially succeeds and then fails (or leaves vectors behind).
    - Verification detects remaining vectors.
    - System rejects the deletion as failed (HTTP 500).
    - Document status is updated to 'deletion_failed'.
    - Stored file and document ID are preserved for retry.
    - Retry completes cleanup cleanly.
    """
    token = _auth_token(client, "partial_fail@aegis.com")
    headers = {"Authorization": f"Bearer {token}"}
    doc_id = _upload_and_process(
        client,
        token,
        "multi_chunk.txt",
        b"Paragraph 1: Welding safety procedures.\n\n"
        b"Paragraph 2: Chemical containment rules.\n\n"
        b"Paragraph 3: Emergency fire egress pathways.",
    )

    db_session.expire_all()
    doc = db_session.get(SafetyDocument, doc_id)
    assert doc is not None
    stored_path = Path(doc.stored_path)
    assert stored_path.is_file()

    real_delete_vectors = delete_document_vectors
    fail_once = True

    def mock_partial_delete_vectors(document_id, client=None, verify=True, organization_id=None):
        nonlocal fail_once
        if fail_once:
            fail_once = False
            # Simulate partial failure: delete only 1 vector, leaving others behind
            collection = get_chunks_collection(organization_id=organization_id)
            vids = get_document_vector_ids(document_id, organization_id=organization_id)
            if len(vids) > 1:
                collection.delete(ids=[vids[0]])
            raise RuntimeError(
                f"ChromaDB deletion incomplete for document '{document_id}': {len(vids) - 1} vector(s) remain."
            )
        return real_delete_vectors(document_id, client=client, verify=verify, organization_id=organization_id)

    with patch("app.routers.documents.delete_document_vectors", side_effect=mock_partial_delete_vectors):
        del_res = client.delete(f"/api/documents/{doc_id}", headers=headers)
        assert del_res.status_code == 500
        assert "incomplete" in del_res.json()["detail"].lower() or "vector" in del_res.json()["detail"].lower()

    # Document must be in deletion_failed state
    db_session.expire_all()
    doc_after = db_session.get(SafetyDocument, doc_id)
    assert doc_after is not None
    assert doc_after.status == "deletion_failed"
    assert "incomplete" in (doc_after.error_message or "").lower()

    # File preserved
    assert stored_path.is_file()

    # RETRY: Second attempt succeeds and purges all remaining vectors
    retry_res = client.delete(f"/api/documents/{doc_id}", headers=headers)
    assert retry_res.status_code == 200
    assert retry_res.json() == {"status": "deleted", "id": doc_id}

    db_session.expire_all()
    assert db_session.get(SafetyDocument, doc_id) is None
    assert not stored_path.exists()
    assert verify_document_vectors_deleted(doc_id)


def test_sqlite_commit_fails_after_vector_deletion(
    client: TestClient, db_session: Session
):
    """
    Scenario: SQLite commit fails after vector deletion has already succeeded (Case B).
    - Document was staged in 'pending_deletion'.
    - ChromaDB vectors were deleted and verified.
    - SQLite commit of db.delete(doc) fails.
    - Transaction rolls back, document record is preserved in SQLite.
    - Endpoint returns 500 with error detail.
    - Retrying the deletion finds 0 remaining vectors, cleans up SQLite record safely.
    """
    token = _auth_token(client, "sql_fail@aegis.com")
    headers = {"Authorization": f"Bearer {token}"}
    doc_id = _upload_and_process(client, token, "db_fail.txt")

    db_session.expire_all()
    doc = db_session.get(SafetyDocument, doc_id)
    assert doc is not None

    real_commit = Session.commit
    commit_count = 0

    def mock_commit(self):
        nonlocal commit_count
        commit_count += 1
        # Call 1 is the staging doc.status = "pending_deletion"
        # Call 2 is the db.delete(doc) commit
        if commit_count == 2:
            raise SQLAlchemyError("Simulated database write lock: disk quota exceeded")
        return real_commit(self)

    with patch.object(Session, "commit", mock_commit):
        del_res = client.delete(f"/api/documents/{doc_id}", headers=headers)
        assert del_res.status_code == 500
        assert "Database" in del_res.json()["detail"] or "database" in del_res.json()["detail"].lower()

    # The document must still exist in SQLite! It was not silently reported deleted!
    db_session.expire_all()
    doc_after = db_session.get(SafetyDocument, doc_id)
    assert doc_after is not None
    assert doc_after.status in ("pending_deletion", "deletion_failed")

    # Vectors in ChromaDB were already deleted
    assert verify_document_vectors_deleted(doc_id)

    # RETRY: The client retries deletion
    retry_res = client.delete(f"/api/documents/{doc_id}", headers=headers)
    assert retry_res.status_code == 200
    assert retry_res.json() == {"status": "deleted", "id": doc_id}

    # Document is now completely deleted from SQLite
    db_session.expire_all()
    assert db_session.get(SafetyDocument, doc_id) is None


def test_physical_file_already_missing(client: TestClient, db_session: Session):
    """
    Scenario: Physical file is already missing from disk when deletion is requested.
    - Deletion must not raise FileNotFoundError or 500.
    - Vectors and SQLite records must be removed cleanly.
    - Returns 200 status deleted.
    """
    token = _auth_token(client, "missing_file@aegis.com")
    headers = {"Authorization": f"Bearer {token}"}
    doc_id = _upload_and_process(client, token, "file_to_remove.txt")

    db_session.expire_all()
    doc = db_session.get(SafetyDocument, doc_id)
    assert doc is not None
    stored_path = Path(doc.stored_path)
    assert stored_path.is_file()

    # Manually remove the physical file before deletion
    stored_path.unlink()
    assert not stored_path.exists()

    # Delete must handle missing file safely
    del_res = client.delete(f"/api/documents/{doc_id}", headers=headers)
    assert del_res.status_code == 200
    assert del_res.json() == {"status": "deleted", "id": doc_id}

    db_session.expire_all()
    assert db_session.get(SafetyDocument, doc_id) is None
    assert verify_document_vectors_deleted(doc_id)


def test_document_has_no_vectors(client: TestClient, db_session: Session):
    """
    Scenario: Document has a physical file and SQLite record, but 0 vectors in ChromaDB.
    - delete_document_vectors returns 0 without error.
    - Physical file is removed.
    - SQLite record is removed.
    - Returns 200 status deleted.
    """
    token = _auth_token(client, "no_vectors@aegis.com")
    headers = {"Authorization": f"Bearer {token}"}
    doc_id = _upload_and_process(client, token, "no_vec_doc.txt")

    # Purge vectors explicitly to simulate a document having 0 vectors
    delete_document_vectors(doc_id)
    assert len(get_document_vector_ids(doc_id)) == 0

    db_session.expire_all()
    doc = db_session.get(SafetyDocument, doc_id)
    assert doc is not None
    stored_path = Path(doc.stored_path)
    assert stored_path.is_file()

    del_res = client.delete(f"/api/documents/{doc_id}", headers=headers)
    assert del_res.status_code == 200
    assert del_res.json() == {"status": "deleted", "id": doc_id}

    db_session.expire_all()
    assert db_session.get(SafetyDocument, doc_id) is None
    assert not stored_path.exists()


def test_document_has_no_physical_file_and_no_vectors(
    client: TestClient, db_session: Session
):
    """
    Scenario: Document has empty stored_path and no vectors.
    - Handled safely and idempotently without errors.
    """
    token = _auth_token(client, "no_file_doc@aegis.com")
    headers = {"Authorization": f"Bearer {token}"}

    user = db_session.query(User).filter(User.email == "no_file_doc@aegis.com").first()
    assert user is not None
    from app.models import OrganizationMember

    membership = db_session.query(OrganizationMember).filter_by(user_id=user.id).first()
    assert membership is not None

    doc = SafetyDocument(
        id="doc_ghost_001",
        organization_id=membership.organization_id,
        owner_id=user.id,
        original_filename="ghost.txt",
        stored_path="",
        content_type="text/plain",
        file_ext=".txt",
        sha256="fake_sha256_ghost",
        status="uploaded",
    )
    db_session.add(doc)
    db_session.commit()

    del_res = client.delete("/api/documents/doc_ghost_001", headers=headers)
    assert del_res.status_code == 200

    db_session.expire_all()
    assert db_session.get(SafetyDocument, "doc_ghost_001") is None


def test_document_deletion_requested_more_than_once(
    client: TestClient, db_session: Session
):
    """
    Scenario: Document deletion requested more than once.
    - First deletion succeeds (200).
    - Second deletion for the same ID returns 404 (already deleted, safe and idempotent).
    """
    token = _auth_token(client, "repeat_del@aegis.com")
    headers = {"Authorization": f"Bearer {token}"}
    doc_id = _upload_and_process(client, token, "repeat_del.txt")

    # First delete
    res1 = client.delete(f"/api/documents/{doc_id}", headers=headers)
    assert res1.status_code == 200

    # Second delete (document already gone)
    res2 = client.delete(f"/api/documents/{doc_id}", headers=headers)
    assert res2.status_code == 404
    assert res2.json()["detail"] == "Document not found."


def test_deletion_leaves_another_documents_vectors_completely_untouched(
    client: TestClient, db_session: Session
):
    """
    Scenario: Another document's vectors remain untouched.
    - Upload Doc Alpha and Doc Beta.
    - Delete Doc Alpha.
    - Doc Alpha vectors are removed.
    - Doc Beta vectors and SQLite records are 100% intact.
    """
    token = _auth_token(client, "multi_doc_iso@aegis.com")
    headers = {"Authorization": f"Bearer {token}"}

    alpha_id = _upload_and_process(client, token, "doc_alpha.txt", b"Alpha rules: wear earplugs.")
    beta_id = _upload_and_process(client, token, "doc_beta.txt", b"Beta rules: inspect crane wire.")

    alpha_doc = db_session.get(SafetyDocument, alpha_id)
    org_id = alpha_doc.organization_id if alpha_doc else 1
    alpha_vectors = get_document_vector_ids(alpha_id, organization_id=org_id)
    beta_vectors = get_document_vector_ids(beta_id, organization_id=org_id)
    assert len(alpha_vectors) >= 1
    assert len(beta_vectors) >= 1

    # Delete Alpha
    del_res = client.delete(f"/api/documents/{alpha_id}", headers=headers)
    assert del_res.status_code == 200

    # Alpha is gone
    assert verify_document_vectors_deleted(alpha_id, organization_id=org_id)
    db_session.expire_all()
    assert db_session.get(SafetyDocument, alpha_id) is None

    # Beta MUST be completely intact
    beta_after = get_document_vector_ids(beta_id, organization_id=org_id)
    assert beta_after == beta_vectors
    for vid in beta_vectors:
        assert get_chunk_by_id(vid, organization_id=org_id) is not None
    assert db_session.get(SafetyDocument, beta_id) is not None


# ==============================================================================
# SECTION 5 RECONCILIATION & ORPHAN-VECTOR CLEANUP TESTS
# ==============================================================================


def test_reconciliation_identifies_and_cleans_orphan_vectors(db_session: Session):
    """
    Verify that reconcile_document_vectors identifies orphan vectors whose document
    does not exist in SQLite, and cleans them up when auto_cleanup=True.
    """
    orphan_doc_id = "orphan_doc_test_888"

    # Add orphan chunks directly to vector store (no corresponding SQLite document)
    chunks = [
        {
            "document_id": orphan_doc_id,
            "document_name": "Ghost Manual.pdf",
            "page_number": 1,
            "chunk_index": 0,
            "text": "Ghost chunk text that was left behind after an unhandled crash.",
        },
        {
            "document_id": orphan_doc_id,
            "document_name": "Ghost Manual.pdf",
            "page_number": 2,
            "chunk_index": 1,
            "text": "Ghost chunk 2 text.",
        },
    ]
    add_chunks_to_vector_store(chunks)

    assert len(get_document_vector_ids(orphan_doc_id)) == 2

    # 1. Identification only (auto_cleanup=False)
    audit = reconcile_document_vectors(orphan_doc_id, db=db_session, auto_cleanup=False)
    assert audit["is_orphan"] is True
    assert audit["vector_count"] == 2
    assert audit["in_sqlite"] is False
    assert audit["cleaned"] is False
    # Vectors still present
    assert len(get_document_vector_ids(orphan_doc_id)) == 2

    # 2. Cleanup (auto_cleanup=True)
    cleanup_res = reconcile_document_vectors(orphan_doc_id, db=db_session, auto_cleanup=True)
    assert cleanup_res["is_orphan"] is True
    assert cleanup_res["cleaned"] is True
    assert cleanup_res["deleted_count"] == 2

    # Vectors must now be completely gone
    assert verify_document_vectors_deleted(orphan_doc_id)


def test_reconciliation_preserves_valid_active_documents(
    client: TestClient, db_session: Session
):
    """
    Verify that reconcile_document_vectors strictly protects valid active documents:
    even if auto_cleanup=True is passed, valid documents are NEVER touched.
    """
    token = _auth_token(client, "valid_protect@aegis.com")
    doc_id = _upload_and_process(client, token, "active_doc.txt")

    doc_row = db_session.get(SafetyDocument, doc_id)
    org_id = doc_row.organization_id if doc_row else 1
    vids_before = get_document_vector_ids(doc_id, organization_id=org_id)
    assert len(vids_before) >= 1

    # Attempt reconciliation with auto_cleanup=True
    audit = reconcile_document_vectors(doc_id, db=db_session, auto_cleanup=True, organization_id=org_id)
    assert audit["is_orphan"] is False
    assert audit["in_sqlite"] is True
    assert audit["sqlite_status"] == "processed"
    assert audit["cleaned"] is False
    assert audit["deleted_count"] == 0

    # Vectors and SQLite document MUST be completely preserved
    vids_after = get_document_vector_ids(doc_id, organization_id=org_id)
    assert vids_after == vids_before
    db_session.expire_all()
    assert db_session.get(SafetyDocument, doc_id) is not None


def test_reconciliation_protects_chk_test_123_0_and_unselected_vectors(
    db_session: Session,
):
    """
    Verify that reconcile_document_vectors avoids deleting the test vector chk_test_123_0
    (document_id 'test_123') when cleaning up another orphan document.
    """
    # Seed the known test vector chk_test_123_0
    add_chunks_to_vector_store(
        [
            {
                "document_id": "test_123",
                "document_name": "Test Artifact.txt",
                "page_number": 1,
                "chunk_index": 0,
                "text": "Existing test vector content chk_test_123_0.",
            }
        ]
    )
    assert get_chunk_by_id("chk_test_123_0") is not None

    # Seed an unrelated orphan document
    target_orphan_id = "orphan_to_clean_777"
    add_chunks_to_vector_store(
        [
            {
                "document_id": target_orphan_id,
                "document_name": "To Clean.txt",
                "page_number": 1,
                "chunk_index": 0,
                "text": "Target orphan content.",
            }
        ]
    )
    assert len(get_document_vector_ids(target_orphan_id)) == 1

    # Reconcile and clean ONLY target_orphan_id
    res = reconcile_document_vectors(target_orphan_id, db=db_session, auto_cleanup=True)
    assert res["cleaned"] is True
    assert res["deleted_count"] == 1
    assert verify_document_vectors_deleted(target_orphan_id)

    # CRITICAL: chk_test_123_0 must STILL exist and remain completely untouched!
    preserved = get_chunk_by_id("chk_test_123_0")
    assert preserved is not None
    assert preserved["document_id"] == "test_123"


def test_scan_orphan_vectors_read_only(client: TestClient, db_session: Session):
    """
    Verify that scan_orphan_vectors discovers orphan documents across the collection
    in a strictly read-only manner without deleting anything.
    """
    token = _auth_token(client, "scanner@aegis.com")
    valid_id = _upload_and_process(client, token, "scanner_valid.txt")

    orphan_id = "scan_orphan_xyz"
    add_chunks_to_vector_store(
        [
            {
                "document_id": orphan_id,
                "document_name": "Scan Orphan.txt",
                "page_number": 1,
                "chunk_index": 0,
                "text": "Orphan text detected by scanner.",
            }
        ]
    )

    orphans = scan_orphan_vectors(db=db_session)
    orphan_ids = [o["document_id"] for o in orphans]

    # Orphan must be identified
    assert orphan_id in orphan_ids
    # Valid document must NOT be identified as orphan
    assert valid_id not in orphan_ids

    # Vectors for orphan must STILL be present because scan is read-only
    assert len(get_document_vector_ids(orphan_id)) == 1


def test_reconcile_endpoint_permissions_and_ownership(
    client: TestClient, db_session: Session
):
    """
    Verify that the POST /api/documents/{id}/reconcile endpoint preserves
    authentication and ownership checks:
    - Unauthenticated request returns 401.
    - Document owned by another user returns 404 (not accessible).
    - Valid owner can reconcile successfully.
    """
    token_user_a = _auth_token(client, "user_a@aegis.com")

    # Create user B in a separate Organization B
    from app.models import Organization, OrganizationMember
    from app.permissions import ROLE_ORG_ADMIN

    org_b = Organization(name="Org B", slug="org-b-reconcile", status="active")
    db_session.add(org_b)
    db_session.flush()
    user_b = User(
        email="user_b@aegis.com",
        full_name="User B Officer",
        password_hash=hash_password("Password1234"),
        is_active=True,
    )
    db_session.add(user_b)
    db_session.flush()
    db_session.add(
        OrganizationMember(
            organization_id=org_b.id,
            user_id=user_b.id,
            role=ROLE_ORG_ADMIN,
            membership_status="active",
        )
    )
    db_session.commit()
    db_session.refresh(user_b)
    token_user_b = create_access_token(user_b.id, user_b.email, organization_id=org_b.id, role=ROLE_ORG_ADMIN)

    headers_a = {"Authorization": f"Bearer {token_user_a}"}
    headers_b = {"Authorization": f"Bearer {token_user_b}"}

    doc_a_id = _upload_and_process(client, token_user_a, "user_a_doc.txt")

    # 1. Unauthenticated request
    res_unauth = client.post(f"/api/documents/{doc_a_id}/reconcile")
    assert res_unauth.status_code == 401

    # 2. User B tries to reconcile User A's document -> 404 Forbidden/NotFound
    res_other = client.post(f"/api/documents/{doc_a_id}/reconcile", headers=headers_b)
    assert res_other.status_code == 404

    # 3. User A reconciles their own document -> 200
    res_owner = client.post(f"/api/documents/{doc_a_id}/reconcile", headers=headers_a)
    assert res_owner.status_code == 200
    data = res_owner.json()
    assert data["document_id"] == doc_a_id
    assert data["is_orphan"] is False
    assert data["cleaned"] is False
