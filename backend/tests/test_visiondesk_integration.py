from __future__ import annotations

import io
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import AgentConversation, DocumentChunk, SafetyDocument, User
from app.routers.agent import agent_chat
from app.security import create_access_token, hash_password
from app.services.agent.nodes import document_retriever_node, response_generator_node
from app.services.agent.state import AgentState
from app.services.knowledge import hybrid_search
from app.services.llm import FALLBACK_INSUFFICIENT_EVIDENCE, generate_grounded_answer, validate_citations


def _create_user(db: Session, email: str, name: str = "Test Officer") -> tuple[User, str]:
    from app.models import Organization, OrganizationMember
    from app.permissions import ROLE_ORG_ADMIN

    slug = f"org-{email.split('@')[0].replace('_', '-')}"
    org = Organization(name=f"{name} Org", slug=slug, status="active")
    db.add(org)
    db.flush()

    user = User(
        email=email,
        full_name=name,
        password_hash=hash_password("Password1234!"),
        is_active=True,
    )
    db.add(user)
    db.flush()
    db.add(
        OrganizationMember(
            organization_id=org.id,
            user_id=user.id,
            role=ROLE_ORG_ADMIN,
            membership_status="active",
        )
    )
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.email, organization_id=org.id, role=ROLE_ORG_ADMIN)
    return user, token


# ==============================================================================
# 1. VISIONDESK QUESTION SUBMISSION
# ==============================================================================


def test_visiondesk_question_submission(authenticated_client: TestClient):
    """
    Verify VisionDesk question submission to /api/agent/chat:
    - Returns HTTP 200 with complete response schema.
    - Includes conversation_id, answer, citations, and workflow_trace.
    """
    res = authenticated_client.post(
        "/api/agent/chat",
        data={"query": "What PPE is required in Zone A according to safety documents?"},
    )
    assert res.status_code == 200
    body = res.json()
    assert "conversation_id" in body
    assert "message_id" in body
    assert "answer" in body
    assert len(body["answer"]) > 10
    assert "citations" in body
    assert len(body["citations"]) > 0
    assert "workflow_trace" in body
    step_names = [s["name"] for s in body["workflow_trace"]]
    assert "document_retriever" in step_names
    assert "response_generator" in step_names


# ==============================================================================
# 2. SHARED HYBRID RETRIEVAL INVOCATION
# ==============================================================================


def test_shared_hybrid_retrieval_invocation(authenticated_client: TestClient):
    """
    Verify that VisionDesk invokes the centralized hybrid_search implementation
    from app.services.knowledge during document retrieval.
    """
    with patch("app.services.agent.nodes.hybrid_search", wraps=hybrid_search) as mock_hybrid:
        res = authenticated_client.post(
            "/api/agent/chat",
            data={"query": "What are the chemical handling procedures for acid spills?"},
        )
        assert res.status_code == 200
        assert mock_hybrid.called
        # Check arguments passed to hybrid_search
        call_args = mock_hybrid.call_args
        query_arg = call_args[0][0]
        chunks_arg = call_args[0][1]
        assert "chemical" in query_arg.lower() or "handling" in query_arg.lower()
        assert isinstance(chunks_arg, list)


# ==============================================================================
# 3. CENTRALIZED LLM INVOCATION (MOCKED GEMINI)
# ==============================================================================


def test_centralized_llm_invocation_mocked(authenticated_client: TestClient, monkeypatch):
    """
    Verify centralized LLM invocation using Gemini when configured:
    - Generates grounded response with valid citations.
    - Preserves response structure in VisionDesk output.
    """
    monkeypatch.setattr("app.services.llm._get_api_key", lambda: "fake-gemini-key")

    mock_response = MagicMock()
    mock_response.text = (
        "Workers entering Zone A must wear a certified safety helmet, high-visibility vest and protective safety shoes.\n"
        "Source: Aegis_Sight_Comprehensive_Workplace_Safety_Policy.pdf, Page 1."
    )

    with patch("google.genai.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = mock_response
        mock_client_cls.return_value = mock_client

        res = authenticated_client.post(
            "/api/agent/chat",
            data={"query": "What PPE is required in Zone A?"},
        )
        assert res.status_code == 200
        body = res.json()
        assert "helmet" in body["answer"].lower()
        assert len(body["citations"]) > 0


# ==============================================================================
# 4. CITATION GENERATION AND STRICT VALIDATION
# ==============================================================================


def test_citation_generation_and_validation():
    """
    Verify strict citation validation:
    - Valid citation matching document and page passes.
    - Mismatched page number fails.
    - Hallucinated document name fails.
    - Empty or insufficient-evidence response is handled correctly.
    """
    retrieved = [
        {
            "document_name": "Aegis_Sight_Comprehensive_Workplace_Safety_Policy.pdf",
            "page_number": 1,
            "passage": "All workers must wear high-visibility vests and hard hats in Zone A.",
        }
    ]

    # Valid citation
    valid_ans = (
        "High-visibility vests and hard hats are mandatory in Zone A.\n"
        "Source: Aegis_Sight_Comprehensive_Workplace_Safety_Policy.pdf, Page 1."
    )
    assert validate_citations(valid_ans, retrieved) is True

    # Invalid page number
    invalid_pg_ans = (
        "High-visibility vests and hard hats are mandatory in Zone A.\n"
        "Source: Aegis_Sight_Comprehensive_Workplace_Safety_Policy.pdf, Page 99."
    )
    assert validate_citations(invalid_pg_ans, retrieved) is False

    # Hallucinated document name
    invalid_doc_ans = (
        "High-visibility vests are required.\n"
        "Source: Non_Existent_Manual.pdf, Page 1."
    )
    assert validate_citations(invalid_doc_ans, retrieved) is False

    # Safe fallback passes
    assert validate_citations(FALLBACK_INSUFFICIENT_EVIDENCE, retrieved) is True


# ==============================================================================
# 5. NO RELEVANT EVIDENCE FOUND
# ==============================================================================


def test_no_relevant_evidence_found(authenticated_client: TestClient):
    """
    Verify that out-of-domain or ungrounded questions return the exact safe fallback
    and zero citations.
    """
    res = authenticated_client.post(
        "/api/agent/chat",
        data={"query": "What is the cafeteria lunch menu for today?"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["answer"] == FALLBACK_INSUFFICIENT_EVIDENCE
    assert body["citations"] == []


# ==============================================================================
# 6. OFFLINE LLM FALLBACK
# ==============================================================================


def test_offline_llm_fallback(authenticated_client: TestClient, monkeypatch):
    """
    Verify that when no Gemini API key is configured (offline mode):
    - System executes local deterministic rule synthesis.
    - Returns verified safety policy facts without network access.
    """
    monkeypatch.setattr("app.services.llm._get_api_key", lambda: "")

    res = authenticated_client.post(
        "/api/agent/chat",
        data={"query": "What PPE is required in Zone A?"},
    )
    assert res.status_code == 200
    body = res.json()
    assert "helmet" in body["answer"].lower()
    assert "vest" in body["answer"].lower()
    assert len(body["citations"]) > 0


# ==============================================================================
# 7. LLM FAILURE HANDLING
# ==============================================================================


def test_llm_failure_handling(authenticated_client: TestClient, monkeypatch):
    """
    Verify that if the external LLM API raises an error or times out:
    - VisionDesk endpoint catches the error safely (no 500 crash).
    - Falls back seamlessly to local deterministic synthesis.
    """
    monkeypatch.setattr("app.services.llm._get_api_key", lambda: "fake-gemini-key")

    with patch("google.genai.Client", side_effect=RuntimeError("Connection to Gemini API timed out")):
        res = authenticated_client.post(
            "/api/agent/chat",
            data={"query": "What PPE is required in Zone A?"},
        )
        assert res.status_code == 200
        body = res.json()
        # Fallback synthesizes grounded answer
        assert "helmet" in body["answer"].lower() or "vest" in body["answer"].lower()
        assert len(body["citations"]) > 0


# ==============================================================================
# 8. UNAUTHORIZED REQUESTS
# ==============================================================================


def test_unauthorized_requests(client: TestClient):
    """
    Verify that requests without valid authentication tokens are rejected (HTTP 401).
    """
    # 1. Chat without token
    res1 = client.post("/api/agent/chat", data={"query": "What are the helmet rules?"})
    assert res1.status_code == 401

    # 2. Conversations list without token
    res2 = client.get("/api/agent/conversations")
    assert res2.status_code == 401

    # 3. Workflows status without token
    res3 = client.get("/api/agent/workflows")
    assert res3.status_code == 401


# ==============================================================================
# 9. EXCLUSION OF PENDING-DELETION DOCUMENTS
# ==============================================================================


def test_exclusion_of_pending_deletion_and_failed_documents(monkeypatch):
    """
    Verify that document_retriever_node strictly filters out documents whose status
    is 'pending_deletion', 'deletion_failed', or 'failed'.
    """
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    from app.database import Base

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(engine)
    session = TestingSession()

    user = User(id=99, email="del_check@aegis.com", password_hash="hash")
    session.add(user)

    # 1. Active document
    doc_active = SafetyDocument(
        id="doc_act_1",
        owner_id=99,
        original_filename="Active_Safety.pdf",
        stored_path="/tmp/act.pdf",
        status="processed",
        file_ext=".pdf",
        sha256="sha_act",
    )
    # 2. Pending deletion document
    doc_pending = SafetyDocument(
        id="doc_pend_2",
        owner_id=99,
        original_filename="Pending_Safety.pdf",
        stored_path="/tmp/pend.pdf",
        status="pending_deletion",
        file_ext=".pdf",
        sha256="sha_pend",
    )
    # 3. Deletion failed document
    doc_failed_del = SafetyDocument(
        id="doc_del_fail_3",
        owner_id=99,
        original_filename="Failed_Del_Safety.pdf",
        stored_path="/tmp/del_fail.pdf",
        status="deletion_failed",
        file_ext=".pdf",
        sha256="sha_del_fail",
    )

    session.add_all([doc_active, doc_pending, doc_failed_del])
    session.add(DocumentChunk(document_id="doc_act_1", chunk_index=0, page_number=1, text="Active policy rule: Always wear steel-toe boots in Zone C."))
    session.add(DocumentChunk(document_id="doc_pend_2", chunk_index=0, page_number=1, text="Pending deletion rule: Wear blue goggles."))
    session.add(DocumentChunk(document_id="doc_del_fail_3", chunk_index=0, page_number=1, text="Failed deletion rule: Wear yellow gloves."))
    session.commit()

    monkeypatch.setattr("app.services.agent.nodes.SessionLocal", lambda: TestingSession())

    state: AgentState = {
        "user_id": 99,
        "query": "What are the policy rules for boots in Zone C?",
        "workflow_trace": [],
    }
    out = document_retriever_node(state)
    retrieved_doc_ids = [c["document_id"] for c in out.get("citations", [])]

    # Only the active document may be retrieved
    assert "doc_act_1" in retrieved_doc_ids
    assert "doc_pend_2" not in retrieved_doc_ids
    assert "doc_del_fail_3" not in retrieved_doc_ids
    session.close()


# ==============================================================================
# 10. USER OWNERSHIP ISOLATION
# ==============================================================================


def test_user_ownership_isolation(client: TestClient, db_session: Session, monkeypatch):
    """
    Verify complete user isolation in VisionDesk:
    - User A's documents cannot be retrieved by User B.
    - User B receives 'no supporting information' when asking about User A's secret content.
    - User B cannot access User A's conversation history (returns 404).
    """
    user_a, token_a = _create_user(db_session, "user_alpha@aegis.com", "User Alpha")
    user_b, token_b = _create_user(db_session, "user_beta@aegis.com", "User Beta")
    from app.models import OrganizationMember

    org_a_id = db_session.query(OrganizationMember).filter_by(user_id=user_a.id).first().organization_id

    # Add secret document owned exclusively by User A's organization
    doc_a = SafetyDocument(
        id="doc_secret_alpha_999",
        organization_id=org_a_id,
        owner_id=user_a.id,
        original_filename="Alpha_Classified_SOP.pdf",
        stored_path="/tmp/alpha.pdf",
        status="processed",
        file_ext=".pdf",
        sha256="sha_alpha_secret",
    )
    db_session.add(doc_a)
    db_session.add(
        DocumentChunk(
            organization_id=org_a_id,
            document_id="doc_secret_alpha_999",
            chunk_index=0,
            page_number=1,
            text="Alpha Secret Code 7788: Emergency evacuation secret bunker code is Alpha-Omega-7788.",
        )
    )
    # Create conversation for User A
    conv_a_id = "conv_alpha_private"
    conv_a = AgentConversation(
        id=conv_a_id,
        organization_id=org_a_id,
        user_id=user_a.id,
        title="Alpha Private Session",
    )
    db_session.add(conv_a)
    db_session.commit()

    TestingSession = db_session.session_factory if hasattr(db_session, "session_factory") else lambda: db_session
    monkeypatch.setattr("app.services.agent.nodes.SessionLocal", TestingSession)

    headers_b = {"Authorization": f"Bearer {token_b}"}

    # 1. User B queries for User A's classified information
    res_b = client.post(
        "/api/agent/chat",
        headers=headers_b,
        data={"query": "What is the secret bunker code Alpha-Omega-7788?"},
    )
    assert res_b.status_code == 200
    body_b = res_b.json()
    # User B must NOT retrieve User A's document or secret code!
    assert "Alpha-Omega-7788" not in body_b["answer"]
    assert body_b["answer"] == FALLBACK_INSUFFICIENT_EVIDENCE
    assert body_b["citations"] == []

    # 2. User B tries to view User A's conversation history -> 404
    res_conv = client.get(f"/api/agent/conversations/{conv_a_id}", headers=headers_b)
    assert res_conv.status_code == 404
    assert "Conversation not found" in res_conv.json()["detail"]
