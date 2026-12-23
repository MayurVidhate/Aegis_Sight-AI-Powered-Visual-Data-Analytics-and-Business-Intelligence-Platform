from __future__ import annotations

from typing import Any, Optional, TypedDict


class AgentWorkflowStep(TypedDict):
    name: str
    label: str
    status: str  # "idle" | "running" | "completed" | "failed" | "awaiting_approval" | "logged_dev" | "skipped" | "not_configured"
    message: str
    duration_ms: float


class AgentState(TypedDict, total=False):
    # Inputs
    user_id: int
    organization_id: Optional[int]
    user_role: Optional[str]
    conversation_id: str
    query: str
    image_bytes: Optional[bytes]
    image_filename: Optional[str]
    image_path: Optional[str]
    image_url: Optional[str]
    job_id: Optional[str]
    zone: Optional[str]
    auto_approve_incident: bool

    # Node A: Query Understanding
    requires_visual: bool
    requires_retrieval: bool
    requires_incident_history: bool
    identified_zone: Optional[str]
    identified_ppe_types: list[str]
    identified_intent: str

    # Node B: Visual Inspector
    visual_findings: dict[str, Any]
    visual_evidence_path: Optional[str]
    visual_evidence_url: Optional[str]

    # Node C: Document Retriever
    retrieved_chunks: list[dict[str, Any]]
    citations: list[dict[str, Any]]

    # Node D: Context Reasoning
    compliance_status: str  # "compliant" | "potential_violation" | "needs_review" | "informational"
    reasoning_summary: str
    uncertainties: list[str]
    recommended_actions: list[str]

    # Node E: Incident Logger
    incident_candidate: Optional[dict[str, Any]]
    incident_record: Optional[dict[str, Any]]

    # Node F: Supervisor Alert
    notification_record: Optional[dict[str, Any]]

    # Node G: Final Output & Trace
    final_answer: str
    workflow_trace: list[dict[str, Any]]
    error: Optional[str]
