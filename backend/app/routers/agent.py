from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.deps import OrgContext, require_permission
from app.models import (
    AgentConversation,
    AgentMessage,
    DetectionJob,
    SafetyIncident,
    SupervisorNotification,
)
from app.permissions import (
    PERM_AGENT_READ,
    PERM_AGENT_USE,
    PERM_INCIDENTS_READ,
    PERM_INCIDENTS_REVIEW,
)
from app.schemas import (
    AgentChatResponseOut,
    AgentConversationOut,
    AgentMessageOut,
    CitationOut,
    EvaluationSummaryOut,
    IncidentApprovalIn,
    IncidentSummaryOut,
    VisualInspectionSummaryOut,
    WorkflowStepStatus,
)
from app.services.agent.evaluation import get_latest_evaluation_summary, run_multimodal_rag_evaluation
from app.services.agent.graph import visiondesk_agent
from app.services.audit import log_activity
from app.services.storage import ensure_within_dir, org_result_dir

logger = logging.getLogger("aegis_sight.router.agent")
router = APIRouter(prefix="/api/agent", tags=["visiondesk-agent"])


def _as_utc(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime.now(timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _incident_to_out(inc: SafetyIncident) -> IncidentSummaryOut:
    return IncidentSummaryOut(
        id=inc.id,
        title=inc.title,
        description=inc.description,
        category=inc.category,
        severity=inc.severity,
        status=inc.status,
        assigned_supervisor=inc.assigned_supervisor,
        visual_evidence_url=inc.visual_evidence_path,
        policy_reference=inc.policy_reference,
        source_document=inc.source_document,
        page_number=inc.page_number,
        notification_status=inc.notification_status,
        created_at=_as_utc(inc.created_at),
        reviewed_at=_as_utc(inc.reviewed_at) if inc.reviewed_at else None,
        reviewed_by=inc.reviewed_by,
    )


@router.post("/chat", response_model=AgentChatResponseOut)
async def agent_chat(
    query: str = Form(...),
    conversation_id: str | None = Form(None),
    job_id: str | None = Form(None),
    zone: str | None = Form(None),
    auto_approve_incident: bool = Form(False),
    file: UploadFile | None = File(None),
    ctx: OrgContext = Depends(require_permission(PERM_AGENT_USE)),
    db: Session = Depends(get_db),
):
    query_clean = query.strip()
    if not query_clean:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Question cannot be empty.")

    active_user_id = ctx.user.id
    org_id = ctx.organization_id

    # Validate referenced job belongs to the active organization
    if job_id:
        job = db.get(DetectionJob, job_id)
        if not job or job.organization_id != org_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Referenced job not found.")

    # Determine or create conversation scoped to active organization and user
    if not conversation_id:
        conversation_id = str(uuid.uuid4())
        conv = AgentConversation(
            id=conversation_id,
            organization_id=org_id,
            user_id=active_user_id,
            title=query_clean[:60],
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        db.add(conv)
        db.commit()
    else:
        conv = db.get(AgentConversation, conversation_id)
        if not conv:
            conv = AgentConversation(
                id=conversation_id,
                organization_id=org_id,
                user_id=active_user_id,
                title=query_clean[:60],
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )
            db.add(conv)
            db.commit()
        elif conv.user_id != active_user_id or conv.organization_id != org_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")

    image_bytes: bytes | None = None
    image_filename: str | None = None
    image_path: str | None = None
    image_url: str | None = None

    if file and file.filename:
        ext = Path(file.filename).suffix.lower()
        if ext not in {".png", ".jpg", ".jpeg", ".webp"}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported image type '{ext}'. Please upload PNG, JPG, or WebP.",
            )
        image_bytes = await file.read()
        max_bytes = settings.max_upload_mb * 1024 * 1024
        if len(image_bytes) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File exceeds maximum allowed upload size of {settings.max_upload_mb} MB.",
            )

        saved_name = f"agent_input_{uuid.uuid4().hex[:12]}{ext}"
        target_dir = org_result_dir(org_id)
        target_path = ensure_within_dir(target_dir, target_dir / saved_name)
        target_path.write_bytes(image_bytes)
        image_filename = Path(file.filename).name
        image_path = str(target_path)
        image_url = f"{settings.public_media_prefix}/org_{org_id}/{saved_name}"

    user_msg_id = str(uuid.uuid4())
    user_msg = AgentMessage(
        id=user_msg_id,
        conversation_id=conversation_id,
        sender="user",
        text=query_clean,
        image_url=image_url,
        created_at=datetime.now(timezone.utc),
    )
    db.add(user_msg)
    db.commit()

    initial_state = {
        "user_id": active_user_id,
        "organization_id": org_id,
        "user_role": ctx.role,
        "conversation_id": conversation_id,
        "query": query_clean,
        "image_bytes": image_bytes,
        "image_filename": image_filename,
        "image_path": image_path,
        "image_url": image_url,
        "job_id": job_id,
        "zone": zone,
        "auto_approve_incident": auto_approve_incident,
        "workflow_trace": [],
    }

    try:
        final_state = visiondesk_agent.invoke(initial_state)
    except Exception as exc:
        logger.exception("LangGraph workflow error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Agent workflow execution encountered an error: {exc}",
        )

    vf_data = final_state.get("visual_findings")
    visual_findings = VisualInspectionSummaryOut(**vf_data) if vf_data else None

    citations = [
        CitationOut(
            document_id=c["document_id"],
            document_name=c["document_name"],
            page_number=c["page_number"],
            passage=c["passage"],
            relevance_score=c["relevance_score"],
        )
        for c in final_state.get("citations", [])
    ]

    inc_data = final_state.get("incident_record")
    incident = IncidentSummaryOut(**inc_data) if inc_data else None
    if incident:
        log_activity(
            db,
            action="incident_created",
            organization_id=org_id,
            user_id=active_user_id,
            resource_type="incident",
            resource_id=incident.id,
            description=f"VisionDesk flagged incident '{incident.title}' ({incident.status}).",
            commit=True,
        )

    workflow_trace = [
        WorkflowStepStatus(
            name=s["name"],
            label=s["label"],
            status=s["status"],
            message=s["message"],
            duration_ms=s["duration_ms"],
        )
        for s in final_state.get("workflow_trace", [])
    ]

    latest_agent_msg = (
        db.query(AgentMessage)
        .filter(AgentMessage.conversation_id == conversation_id, AgentMessage.sender == "agent")
        .order_by(AgentMessage.created_at.desc())
        .first()
    )
    msg_id = latest_agent_msg.id if latest_agent_msg else str(uuid.uuid4())

    return AgentChatResponseOut(
        conversation_id=conversation_id,
        message_id=msg_id,
        query=query_clean,
        answer=final_state.get("final_answer", "No response generated."),
        visual_findings=visual_findings,
        citations=citations,
        incident=incident,
        workflow_trace=workflow_trace,
        recommended_actions=final_state.get("recommended_actions", []),
        created_at=datetime.now(timezone.utc),
    )


@router.get("/conversations", response_model=list[AgentConversationOut])
def list_conversations(
    ctx: OrgContext = Depends(require_permission(PERM_AGENT_READ)),
    db: Session = Depends(get_db),
):
    convs = (
        db.query(AgentConversation)
        .filter(
            AgentConversation.organization_id == ctx.organization_id,
            AgentConversation.user_id == ctx.user.id,
        )
        .order_by(AgentConversation.updated_at.desc())
        .limit(20)
        .all()
    )
    results: list[AgentConversationOut] = []
    for c in convs:
        count = db.query(AgentMessage).filter(AgentMessage.conversation_id == c.id).count()
        results.append(
            AgentConversationOut(
                id=c.id,
                title=c.title,
                message_count=count,
                created_at=_as_utc(c.created_at),
                updated_at=_as_utc(c.updated_at),
            )
        )
    return results


@router.get("/conversations/{conversation_id}", response_model=list[AgentMessageOut])
def get_conversation_history(
    conversation_id: str,
    ctx: OrgContext = Depends(require_permission(PERM_AGENT_READ)),
    db: Session = Depends(get_db),
):
    conv = db.get(AgentConversation, conversation_id)
    if not conv or conv.user_id != ctx.user.id or conv.organization_id != ctx.organization_id:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    msgs = (
        db.query(AgentMessage)
        .filter(AgentMessage.conversation_id == conversation_id)
        .order_by(AgentMessage.created_at.asc())
        .all()
    )

    out: list[AgentMessageOut] = []
    for m in msgs:
        citations = []
        if m.citations_json:
            try:
                raw_c = json.loads(m.citations_json)
                citations = [CitationOut(**c) for c in raw_c]
            except Exception:
                pass

        vf = None
        if m.visual_findings_json:
            try:
                raw_vf = json.loads(m.visual_findings_json)
                vf = VisualInspectionSummaryOut(**raw_vf)
            except Exception:
                pass

        trace = []
        if m.workflow_trace_json:
            try:
                raw_tr = json.loads(m.workflow_trace_json)
                trace = [WorkflowStepStatus(**t) for t in raw_tr]
            except Exception:
                pass

        inc = (
            db.query(SafetyIncident)
            .filter(
                SafetyIncident.conversation_id == conversation_id,
                SafetyIncident.organization_id == ctx.organization_id,
            )
            .first()
        )
        incident_out = _incident_to_out(inc) if inc else None

        out.append(
            AgentMessageOut(
                id=m.id,
                conversation_id=m.conversation_id,
                sender=m.sender,
                text=m.text,
                image_url=m.image_url,
                evidence_url=m.evidence_url,
                citations=citations,
                visual_findings=vf,
                workflow_trace=trace,
                incident=incident_out,
                created_at=_as_utc(m.created_at),
            )
        )
    return out


@router.get("/incidents", response_model=list[IncidentSummaryOut])
def list_incidents(
    status_filter: str | None = Query(None, alias="status"),
    ctx: OrgContext = Depends(require_permission(PERM_INCIDENTS_READ)),
    db: Session = Depends(get_db),
):
    query = (
        db.query(SafetyIncident)
        .filter(SafetyIncident.organization_id == ctx.organization_id)
        .order_by(SafetyIncident.created_at.desc())
    )
    if status_filter:
        query = query.filter(SafetyIncident.status == status_filter)
    incidents = query.limit(50).all()
    return [_incident_to_out(i) for i in incidents]


@router.post("/incidents/{incident_id}/approve", response_model=IncidentSummaryOut)
def approve_incident(
    incident_id: str,
    payload: IncidentApprovalIn,
    ctx: OrgContext = Depends(require_permission(PERM_INCIDENTS_REVIEW)),
    db: Session = Depends(get_db),
):
    inc = db.get(SafetyIncident, incident_id)
    if not inc or inc.organization_id != ctx.organization_id:
        raise HTTPException(status_code=404, detail="Safety incident not found.")

    action = payload.action.lower()
    reviewer = ctx.user.full_name or ctx.user.email

    if action == "approve":
        inc.status = "logged"
    elif action == "escalate":
        inc.status = "escalated"
    elif action == "reject":
        inc.status = "rejected"
    else:
        raise HTTPException(status_code=400, detail="Action must be 'approve', 'escalate', or 'reject'.")

    inc.reviewed_at = datetime.now(timezone.utc)
    inc.reviewed_by = reviewer

    if payload.assigned_supervisor:
        inc.assigned_supervisor = payload.assigned_supervisor

    current_trail = []
    if inc.audit_trail_json:
        try:
            current_trail = json.loads(inc.audit_trail_json)
        except Exception:
            pass

    current_trail.append(
        {
            "action": f"human_{action}",
            "reviewer": reviewer,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "notes": payload.notes,
        }
    )
    inc.audit_trail_json = json.dumps(current_trail)

    if inc.status in ("logged", "escalated") and inc.notification_status in ("pending", "not_configured"):
        recipient = inc.assigned_supervisor or settings.supervisor_email
        notif_status = "logged_dev"
        error_msg = None

        if settings.smtp_host and settings.smtp_user and settings.smtp_from:
            try:
                import smtplib
                from email.mime.text import MIMEText

                body_text = (
                    f"AEGIS SIGHT WORKPLACE SAFETY ALERT (APPROVED)\n\n"
                    f"Incident ID: {inc.id}\n"
                    f"Status: {inc.status.upper()}\n"
                    f"Approved By: {reviewer}\n"
                    f"Notes: {payload.notes or 'None'}\n"
                    f"Description: {inc.description}\n"
                    f"Policy: {inc.policy_reference or 'General'}\n"
                    f"Evidence: {inc.visual_evidence_path or 'None'}\n"
                )
                msg = MIMEText(body_text)
                msg["Subject"] = f"[APPROVED ALERT] {inc.title} ({inc.severity.upper()})"
                msg["From"] = settings.smtp_from
                msg["To"] = recipient

                with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as s:
                    if settings.smtp_use_tls:
                        s.starttls()
                    if settings.smtp_password:
                        s.login(settings.smtp_user, settings.smtp_password)
                    s.sendmail(settings.smtp_from, [recipient], msg.as_string())
                notif_status = "sent"
            except Exception as exc:
                notif_status = "failed"
                error_msg = str(exc)
        else:
            notif_status = "logged_dev"
            logger.info("[DEV APPROVED ALERT] %s -> %s", inc.title, recipient)

        inc.notification_status = notif_status

        notif = SupervisorNotification(
            incident_id=inc.id,
            recipient=recipient,
            subject=f"[APPROVED ALERT] {inc.title}",
            status=notif_status,
            error_message=error_msg,
            sent_at=datetime.now(timezone.utc),
        )
        db.add(notif)

    log_activity(
        db,
        action="incident_reviewed",
        organization_id=ctx.organization_id,
        user_id=ctx.user.id,
        resource_type="incident",
        resource_id=inc.id,
        description=f"Reviewed incident {inc.id}: action={action}, status={inc.status}.",
    )
    db.commit()
    db.refresh(inc)
    return _incident_to_out(inc)


@router.get("/workflows")
def get_active_workflows(
    ctx: OrgContext = Depends(require_permission(PERM_AGENT_READ)),
    db: Session = Depends(get_db),
):
    """Returns status summary of recent agent workflow executions scoped to the active organization."""
    recent_incidents = (
        db.query(SafetyIncident)
        .filter(SafetyIncident.organization_id == ctx.organization_id)
        .order_by(SafetyIncident.created_at.desc())
        .limit(10)
        .all()
    )
    awaiting_count = (
        db.query(SafetyIncident)
        .filter(
            SafetyIncident.organization_id == ctx.organization_id,
            SafetyIncident.status == "awaiting_approval",
        )
        .count()
    )
    logged_count = (
        db.query(SafetyIncident)
        .filter(
            SafetyIncident.organization_id == ctx.organization_id,
            SafetyIncident.status.in_(["logged", "escalated"]),
        )
        .count()
    )

    return {
        "status": "online",
        "active_nodes": [
            {"name": "query_understanding", "label": "Query Understanding", "status": "idle"},
            {"name": "visual_inspector", "label": "Visual Inspector", "status": "idle"},
            {"name": "document_retriever", "label": "Document Retriever", "status": "idle"},
            {"name": "context_reasoning", "label": "Context Reasoning", "status": "idle"},
            {"name": "incident_logger", "label": "Incident Logger", "status": "idle"},
            {"name": "supervisor_alert", "label": "Supervisor Alert", "status": "idle"},
            {"name": "response_generator", "label": "Response Generator", "status": "idle"},
        ],
        "incidents_awaiting_approval": awaiting_count,
        "incidents_logged": logged_count,
        "recent_incidents": [_incident_to_out(i) for i in recent_incidents],
    }


@router.post("/evaluate", response_model=EvaluationSummaryOut)
def trigger_evaluation(ctx: OrgContext = Depends(require_permission(PERM_AGENT_USE))):
    """Executes empirical Multimodal RAG evaluation against the active organization's Knowledge Base."""
    try:
        summary = run_multimodal_rag_evaluation(k=3, organization_id=ctx.organization_id)
        return EvaluationSummaryOut(**summary)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Evaluation failed: {exc}")


@router.get("/evaluation-results", response_model=EvaluationSummaryOut)
def get_evaluation_results(ctx: OrgContext = Depends(require_permission(PERM_AGENT_READ))):
    """Retrieves the latest empirical evaluation metrics for the active organization."""
    summary = get_latest_evaluation_summary(organization_id=ctx.organization_id)
    if not summary:
        summary = run_multimodal_rag_evaluation(k=3, organization_id=ctx.organization_id)
    return EvaluationSummaryOut(**summary)
