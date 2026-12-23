from __future__ import annotations

import io
from pathlib import Path
from PIL import Image
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import AgentConversation, AgentMessage, SafetyIncident, User
from app.services.agent.evaluation import get_latest_evaluation_summary, run_multimodal_rag_evaluation
from app.services.agent.graph import visiondesk_agent
from app.services.agent.nodes import (
    context_reasoning_node,
    document_retriever_node,
    incident_logger_node,
    query_understanding_node,
    supervisor_alert_node,
)
from app.services.agent.state import AgentState


def _dummy_image_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (100, 100), color=(50, 100, 150)).save(buf, format="JPEG")
    return buf.getvalue()


def test_query_understanding():
    state: AgentState = {
        "query": "Is this worker in Zone A wearing the required safety helmet and vest?",
        "workflow_trace": [],
    }
    res = query_understanding_node(state)
    assert res["identified_zone"] == "Zone A"
    assert "helmet" in res["identified_ppe_types"]
    assert "vest" in res["identified_ppe_types"]
    assert res["requires_retrieval"] is True


def test_document_retriever(db_session: Session, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("app.services.agent.nodes.SessionLocal", lambda: db_session)
    state: AgentState = {
        "user_id": 1,
        "query": "What PPE is required in Zone A?",
        "identified_zone": "Zone A",
        "workflow_trace": [],
    }
    res = document_retriever_node(state)
    assert "citations" in res
    assert len(res["citations"]) > 0
    top = res["citations"][0]
    assert "page_number" in top
    assert "document_name" in top
    assert len(top["passage"]) > 10


def test_context_reasoning_violation_and_compliance():
    # 1. Violation case: Worker missing helmet
    violation_state: AgentState = {
        "query": "Check PPE for this worker",
        "identified_zone": "Zone A",
        "visual_findings": {
            "worker_count": 1,
            "detected_ppe": ["vest"],
            "missing_ppe": ["helmet"],
            "uncertain_items": [],
        },
        "citations": [
            {
                "document_name": "Workplace_Safety_Policy.pdf",
                "page_number": 1,
                "passage": "Workers entering Zone A must wear a certified safety helmet and vest.",
                "relevance_score": 0.85,
            }
        ],
        "workflow_trace": [],
    }
    r1 = context_reasoning_node(violation_state)
    assert r1["compliance_status"] == "potential_violation"
    assert r1["incident_candidate"] is not None
    assert "helmet" in r1["incident_candidate"]["title"].lower()

    # 2. Compliant case
    compliant_state: AgentState = {
        "query": "Check PPE",
        "identified_zone": "Zone A",
        "visual_findings": {
            "worker_count": 1,
            "detected_ppe": ["helmet", "vest"],
            "missing_ppe": [],
            "uncertain_items": [],
        },
        "citations": [],
        "workflow_trace": [],
    }
    r2 = context_reasoning_node(compliant_state)
    assert r2["compliance_status"] == "compliant"
    assert r2["incident_candidate"] is None


def test_incident_logger_and_deduplication(db_session, monkeypatch):
    monkeypatch.setattr("app.services.agent.nodes.SessionLocal", lambda: db_session)
    state: AgentState = {
        "conversation_id": "test-conv-1",
        "identified_zone": "Zone A",
        "image_filename": "site_cam_01.jpg",
        "auto_approve_incident": False,
        "incident_candidate": {
            "title": "PPE Violation: No Helmet in Zone A",
            "category": "PPE Non-Compliance",
            "severity": "high",
            "description": "Worker observed without helmet.",
            "source_document": "Safety_Policy.pdf",
            "page_number": 1,
            "policy_reference": "Safety_Policy.pdf - Page 1",
            "rule_key": "helmet",
        },
        "workflow_trace": [],
    }

    # 1. First logging attempt -> Creates incident
    res1 = incident_logger_node(state)
    assert res1["incident_record"] is not None
    inc_id = res1["incident_record"]["id"]
    assert inc_id.startswith("INC-")
    assert res1["incident_record"]["status"] == "awaiting_approval"

    # 2. Second attempt with identical seed -> Deduplication prevents duplicate
    res2 = incident_logger_node(state)
    assert res2["incident_record"] is not None
    assert res2["incident_record"]["id"] == inc_id  # Reused existing incident!


def test_supervisor_alert_dev_fallback(db_session: Session, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("app.services.agent.nodes.SessionLocal", lambda: db_session)
    state: AgentState = {
        "incident_record": {
            "id": "INC-TEST-9999",
            "title": "Severe Chemical Exposure Risk",
            "severity": "critical",
            "category": "Hazard",
            "status": "logged",
            "description": "Chemical splash without required gloves.",
            "policy_reference": "Chemical Safety - Page 2",
            "visual_evidence_url": "/media/test.jpg",
        },
        "workflow_trace": [],
    }
    res = supervisor_alert_node(state)
    assert res["notification_record"] is not None
    # In local testing without SMTP, status should gracefully fallback to logged_dev
    assert res["notification_record"]["status"] in ("logged_dev", "sent")


def test_full_langgraph_invocation(db_session: Session, monkeypatch: pytest.MonkeyPatch):
    from sqlalchemy.orm import sessionmaker
    TestingSession = sessionmaker(bind=db_session.get_bind(), autoflush=False, autocommit=False, future=True)
    monkeypatch.setattr("app.services.agent.nodes.SessionLocal", TestingSession)
    monkeypatch.setattr("app.database.SessionLocal", TestingSession)

    initial_state = {
        "user_id": 1,
        "conversation_id": "langgraph-test-conv",
        "query": "What PPE is required in Zone A according to safety documents?",
        "auto_approve_incident": False,
        "workflow_trace": [],
    }
    out = visiondesk_agent.invoke(initial_state)
    assert "final_answer" in out
    assert len(out["final_answer"]) > 20
    assert len(out["workflow_trace"]) >= 4

    step_names = [s["name"] for s in out["workflow_trace"]]
    assert "query_understanding" in step_names
    assert "document_retriever" in step_names
    assert "context_reasoning" in step_names
    assert "response_generator" in step_names


def test_agent_chat_api(authenticated_client: TestClient):
    response = authenticated_client.post(
        "/api/agent/chat",
        data={"query": "What are the helmet requirements in Zone A?"},
    )
    assert response.status_code == 200
    body = response.json()
    assert "conversation_id" in body
    assert "answer" in body
    assert len(body["citations"]) > 0
    assert "workflow_trace" in body
    assert len(body["workflow_trace"]) >= 4


def test_incident_approval_api(authenticated_client: TestClient, db_session: Session):
    # Seed an awaiting_approval incident
    inc = SafetyIncident(
        id="INC-APPROVE-TEST",
        organization_id=1,
        title="Test Incident for Human Approval",
        description="Worker without hardhat",
        category="PPE Non-Compliance",
        severity="high",
        status="awaiting_approval",
        assigned_supervisor="supervisor@aegis.com",
    )
    db_session.add(inc)
    db_session.commit()

    # Approve incident via API
    res = authenticated_client.post(
        f"/api/agent/incidents/{inc.id}/approve",
        json={"action": "approve", "notes": "Approved by EHS Manager"},
    )
    assert res.status_code == 200
    updated = res.json()
    assert updated["status"] == "logged"
    assert updated["reviewed_by"] is not None


def test_evaluation_engine(db_session: Session, monkeypatch: pytest.MonkeyPatch):
    from sqlalchemy.orm import sessionmaker
    TestingSession = sessionmaker(bind=db_session.get_bind(), autoflush=False, autocommit=False, future=True)
    monkeypatch.setattr("app.services.agent.evaluation.SessionLocal", TestingSession)
    monkeypatch.setattr("app.database.SessionLocal", TestingSession)

    summary = run_multimodal_rag_evaluation(k=3)
    assert summary["total_queries"] >= 5
    assert summary["mean_recall_at_k"] > 0.0
    assert summary["mean_reciprocal_rank"] > 0.0
    assert summary["mean_grounding_score"] > 0.0
    assert len(summary["queries"]) >= 5

    loaded = get_latest_evaluation_summary()
    assert loaded is not None
    assert loaded["evaluation_run_id"] == summary["evaluation_run_id"]


def test_agent_image_upload_e2e(authenticated_client: TestClient):
    img_bytes = _dummy_image_bytes()
    response = authenticated_client.post(
        "/api/agent/chat",
        data={
            "query": "Is this worker in Zone A wearing the required safety helmet?",
            "zone": "Zone A",
            "auto_approve_incident": "false",
        },
        files={"file": ("site_sample.jpg", img_bytes, "image/jpeg")},
    )
    assert response.status_code == 200
    body = response.json()
    assert "conversation_id" in body
    assert "visual_findings" in body
    assert body["visual_findings"] is not None
    assert body["visual_findings"]["annotated_evidence_url"] is not None
    assert len(body["citations"]) > 0

    # Verify visual_inspector executed in workflow_trace
    step_map = {s["name"]: s["status"] for s in body["workflow_trace"]}
    assert step_map.get("visual_inspector") == "completed"
    assert step_map.get("document_retriever") == "completed"
    assert step_map.get("context_reasoning") == "completed"


def test_conversations_and_workflows_api(authenticated_client: TestClient):
    # 1. Test workflows endpoint
    wf_res = authenticated_client.get("/api/agent/workflows")
    assert wf_res.status_code == 200
    wf_body = wf_res.json()
    assert wf_body["status"] == "online"
    assert len(wf_body["active_nodes"]) == 7

    # 2. Test conversations endpoint
    convs_res = authenticated_client.get("/api/agent/conversations")
    assert convs_res.status_code == 200
    assert isinstance(convs_res.json(), list)

    # 3. Test evaluation results endpoint
    eval_res = authenticated_client.get("/api/agent/evaluation-results")
    assert eval_res.status_code == 200
    eval_body = eval_res.json()
    assert eval_body["mean_recall_at_k"] > 0.0
