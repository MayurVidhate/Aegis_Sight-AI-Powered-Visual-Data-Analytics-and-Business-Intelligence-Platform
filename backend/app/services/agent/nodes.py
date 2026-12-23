from __future__ import annotations

import hashlib
import json
import logging
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from app.config import AGENT_DIR, MODELS_DIR, RESULT_DIR, settings
from app.database import SessionLocal
from app.deps import get_detector
from app.models import (
    AgentConversation,
    AgentMessage,
    DetectionJob,
    DocumentChunk,
    Organization,
    SafetyDocument,
    SafetyIncident,
    SafetyRule,
    SupervisorNotification,
    User,
    Violation,
)
from app.services.storage import ensure_org_rules, get_or_create_settings, org_result_dir
from app.services.agent.state import AgentState, AgentWorkflowStep
from app.services.annotate import annotate_frame
from app.services.detector import Detector, YOLODetector
from app.services.knowledge import clean_text, compute_chunk_relevance, hybrid_search
from app.services.llm import FALLBACK_INSUFFICIENT_EVIDENCE, generate_grounded_answer
from app.services.rules import Box, ViolationDraft, associated_ppe, evaluate_frame, parse_aliases

logger = logging.getLogger("aegis_sight.agent")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _append_trace(
    state: AgentState,
    name: str,
    label: str,
    status: str,
    message: str,
    start_time: float,
) -> None:
    duration_ms = round((time.time() - start_time) * 1000, 1)
    if "workflow_trace" not in state or state["workflow_trace"] is None:
        state["workflow_trace"] = []
    state["workflow_trace"].append(
        {
            "name": name,
            "label": label,
            "status": status,
            "message": message,
            "duration_ms": duration_ms,
        }
    )


# ==============================================================================
# NODE 1: QUERY UNDERSTANDING AGENT
# ==============================================================================


def query_understanding_node(state: AgentState) -> dict[str, Any]:
    t0 = time.time()
    query = state.get("query", "").strip()
    q_low = query.lower()

    # 1. Identify Zone
    identified_zone = state.get("zone")
    if not identified_zone:
        zm = re.search(r"\bzone\s*([a-d])\b", q_low, re.IGNORECASE)
        if zm:
            identified_zone = f"Zone {zm.group(1).upper()}"

    # 2. Identify PPE Keywords
    ppe_types: list[str] = []
    if re.search(r"\b(helmet|hard\s*hat|head\s*protection)\b", q_low):
        ppe_types.append("helmet")
    if re.search(r"\b(vest|hi-?vis|reflective)\b", q_low):
        ppe_types.append("vest")
    if re.search(r"\b(goggle|safety\s*glasses|eye\s*protection)\b", q_low):
        ppe_types.append("goggles")
    if re.search(r"\b(glove|hand\s*protection)\b", q_low):
        ppe_types.append("gloves")
    if re.search(r"\b(boot|safety\s*shoes|footwear)\b", q_low):
        ppe_types.append("boots")

    # 3. Determine required tools
    has_image = bool(state.get("image_bytes") or state.get("image_path") or state.get("job_id"))
    requires_visual = has_image or bool(re.search(r"\b(this worker|in this image|uploaded image|wearing|photo|picture)\b", q_low))
    requires_incident_history = bool(
        re.search(r"\b(recent incidents|violation alert|alert this morning|incident history|past violations|show incidents)\b", q_low)
    )
    requires_retrieval = True  # Always search policy knowledge for context grounding

    # 4. Formulate Intent
    if requires_incident_history:
        intent = "incident_investigation"
    elif has_image:
        intent = "visual_compliance_inspection"
    elif ppe_types or identified_zone:
        intent = "policy_inquiry"
    else:
        intent = "general_safety_qa"

    msg = f"Intent: {intent}. Zone: {identified_zone or 'Not specified'}. Visual: {requires_visual}. Retrieval: {requires_retrieval}."
    _append_trace(state, "query_understanding", "Query Understanding", "completed", msg, t0)

    return {
        "requires_visual": requires_visual,
        "requires_retrieval": requires_retrieval,
        "requires_incident_history": requires_incident_history,
        "identified_zone": identified_zone,
        "identified_ppe_types": ppe_types,
        "identified_intent": intent,
        "workflow_trace": state["workflow_trace"],
    }


# ==============================================================================
# NODE 2: VISUAL INSPECTOR AGENT
# ==============================================================================


def visual_inspector_node(state: AgentState) -> dict[str, Any]:
    t0 = time.time()
    if not state.get("requires_visual") or not (state.get("image_bytes") or state.get("image_path") or state.get("job_id")):
        _append_trace(state, "visual_inspector", "Visual Inspector", "skipped", "No image or job reference provided.", t0)
        return {
            "visual_findings": {
                "worker_count": 0,
                "detected_ppe": [],
                "missing_ppe": [],
                "uncertain_items": [],
                "annotated_evidence_url": None,
                "raw_detections": [],
            },
            "visual_evidence_path": None,
            "visual_evidence_url": None,
            "workflow_trace": state["workflow_trace"],
        }

    db = SessionLocal()
    try:
        org_id = state.get("organization_id")
        # Load rules scoped to active organization
        if org_id is not None:
            rules = ensure_org_rules(db, org_id)
            org_settings = get_or_create_settings(db, organization_id=org_id)
        else:
            rules = db.query(SafetyRule).all()
            org_settings = None

        # Load detector and pick best model (prefer ppe_v2.pt if available for rich PPE classes)
        detector = get_detector()
        v2_path = MODELS_DIR / "ppe_v2.pt"
        v1_path = MODELS_DIR / "ppe.pt"
        active_model = str(v2_path) if v2_path.is_file() else (org_settings.model_path if org_settings else str(v1_path))

        info = detector.status(active_model)
        model_classes = info.class_names

        image_bgr: np.ndarray | None = None

        if state.get("image_bytes"):
            raw_bytes = state["image_bytes"]
            nparr = np.frombuffer(raw_bytes, np.uint8)
            image_bgr = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        elif state.get("image_path"):
            image_bgr = cv2.imread(state["image_path"])
        elif state.get("job_id"):
            job = db.get(DetectionJob, state["job_id"])
            if job and (org_id is None or job.organization_id == org_id) and job.stored_path:
                source_p = Path(job.stored_path)
                if source_p.is_file():
                    image_bgr = cv2.imread(str(source_p))

        if image_bgr is None:
            _append_trace(state, "visual_inspector", "Visual Inspector", "failed", "Unable to decode visual media.", t0)
            return {
                "visual_findings": {
                    "worker_count": 0,
                    "detected_ppe": [],
                    "missing_ppe": [],
                    "uncertain_items": ["Failed to load image"],
                    "annotated_evidence_url": None,
                    "raw_detections": [],
                },
                "workflow_trace": state["workflow_trace"],
            }

        # Run YOLO inference
        boxes = detector.predict(image_bgr, active_model, confidence=0.30, iou=0.45)

        # Evaluate rules and missing items
        drafts: list[ViolationDraft] = evaluate_frame(boxes, rules, model_classes, frame_index=0, timestamp_ms=0)

        # Worker boxes
        person_aliases = {"person", "worker"}
        person_boxes = [b for b in boxes if b.class_name.lower() in person_aliases]

        # Analyze detected PPE
        detected_ppe = list({b.class_name for b in boxes if b.class_name.lower() not in person_aliases and not b.class_name.lower().startswith("no_")})

        # Identify missing PPE from drafts and explicit negative classes
        missing_ppe_set = set()
        for draft in drafts:
            if draft.status == "potential_violation":
                missing_ppe_set.add(draft.rule_key)

        # If model outputs explicit negative classes (e.g. ppe_v2 has 'no_helmet', 'no_goggle')
        for b in boxes:
            if b.class_name == "no_helmet":
                missing_ppe_set.add("helmet")
            elif b.class_name == "no_goggle":
                missing_ppe_set.add("goggles")
            elif b.class_name == "no_gloves":
                missing_ppe_set.add("gloves")
            elif b.class_name == "no_boots":
                missing_ppe_set.add("boots")

        missing_ppe = sorted(list(missing_ppe_set))

        # Uncertain items
        uncertain_items: list[str] = []
        rule_keys_in_system = {r.rule_key for r in rules if r.enabled}
        for rk in rule_keys_in_system:
            # Check if model supports this rule's classes
            target_rule = next((r for r in rules if r.rule_key == rk), None)
            if target_rule:
                aliases = parse_aliases(target_rule.class_aliases)
                if not any(a.lower() in [mc.lower() for mc in model_classes] for a in aliases):
                    uncertain_items.append(f"{rk} (not detectable by current model {Path(active_model).name})")

        # Generate annotated evidence image in organization-isolated directory
        annotated_img = annotate_frame(image_bgr.copy(), boxes, drafts)
        evidence_filename = f"agent_evidence_{uuid.uuid4().hex[:12]}.jpg"
        target_result_dir = org_result_dir(org_id)
        evidence_path = target_result_dir / evidence_filename
        cv2.imwrite(str(evidence_path), annotated_img)
        if org_id is not None:
            evidence_url = f"{settings.public_media_prefix}/org_{int(org_id)}/{evidence_filename}"
        else:
            evidence_url = f"{settings.public_media_prefix}/{evidence_filename}"

        raw_detections = [
            {
                "class_name": b.class_name,
                "confidence": round(b.confidence, 3),
                "box": [round(b.x1, 1), round(b.y1, 1), round(b.x2, 1), round(b.y2, 1)],
                "status": "violation" if any(b.class_name in d.reason for d in drafts) else "detected",
            }
            for b in boxes
        ]

        findings = {
            "worker_count": len(person_boxes),
            "detected_ppe": detected_ppe,
            "missing_ppe": missing_ppe,
            "uncertain_items": uncertain_items,
            "annotated_evidence_url": evidence_url,
            "raw_detections": raw_detections,
        }

        msg = f"Detected {len(person_boxes)} worker(s). PPE detected: {detected_ppe or 'None'}. Missing: {missing_ppe or 'None'}."
        _append_trace(state, "visual_inspector", "Visual Inspector", "completed", msg, t0)

        return {
            "visual_findings": findings,
            "visual_evidence_path": str(evidence_path),
            "visual_evidence_url": evidence_url,
            "workflow_trace": state["workflow_trace"],
        }
    finally:
        db.close()


# ==============================================================================
# NODE 3: DOCUMENT RETRIEVER AGENT (MULTIMODAL RAG)
# ==============================================================================


def document_retriever_node(state: AgentState) -> dict[str, Any]:
    t0 = time.time()
    db = SessionLocal()
    try:
        # Load indexed chunks from processed documents with strict organization isolation
        org_id = state.get("organization_id")
        q = (
            db.query(DocumentChunk, SafetyDocument)
            .join(SafetyDocument, DocumentChunk.document_id == SafetyDocument.id)
            .filter(SafetyDocument.status == "processed")
        )
        if org_id is not None:
            q = q.filter(SafetyDocument.organization_id == org_id)
        else:
            user_id = state.get("user_id")
            if user_id is not None:
                q = q.filter(SafetyDocument.owner_id == user_id)

        chunk_rows = q.order_by(DocumentChunk.chunk_index.asc()).all()

        if not chunk_rows:
            _append_trace(
                state,
                "document_retriever",
                "Document Retriever",
                "completed",
                "No processed safety documents found in Knowledge Base.",
                t0,
            )
            return {
                "retrieved_chunks": [],
                "citations": [],
                "workflow_trace": state["workflow_trace"],
            }

        # Build corpus dicts
        chunks = [
            {
                "document_id": doc.id,
                "document_name": doc.original_filename,
                "page_number": c.page_number,
                "chunk_index": c.chunk_index,
                "text": c.text,
            }
            for c, doc in chunk_rows
        ]

        # Construct optimized retrieval query
        query_parts = [state.get("query", "")]
        if state.get("identified_zone"):
            query_parts.append(state["identified_zone"])
        if state.get("visual_findings"):
            missing = state["visual_findings"].get("missing_ppe", [])
            if missing:
                query_parts.append(f"mandatory {' '.join(missing)} requirements")

        full_query = " ".join(query_parts).strip()
        hits = hybrid_search(full_query, chunks, limit=5, organization_id=org_id)

        # Select top hits with relevance threshold
        top_citations: list[dict[str, Any]] = []
        retrieved_chunks: list[dict[str, Any]] = []

        for h in hits:
            if h.score < 0.08:
                continue
            citation = {
                "document_id": h.document_id,
                "document_name": h.document_name,
                "page_number": h.page_number,
                "passage": clean_text(h.passage),
                "relevance_score": round(float(h.score), 3),
            }
            top_citations.append(citation)
            retrieved_chunks.append({
                "document_id": h.document_id,
                "document_name": h.document_name,
                "page_number": h.page_number,
                "chunk_index": h.chunk_index,
                "text": h.passage,
                "relevance_score": round(float(h.score), 3),
            })

        hit_count = len(top_citations)
        top_name = top_citations[0]["document_name"] if hit_count else "None"
        msg = f"Retrieved {hit_count} passage(s). Top match: {top_name} (Page {top_citations[0]['page_number'] if hit_count else 'N/A'})."
        _append_trace(state, "document_retriever", "Document Retriever", "completed", msg, t0)

        return {
            "retrieved_chunks": retrieved_chunks,
            "citations": top_citations,
            "workflow_trace": state["workflow_trace"],
        }
    finally:
        db.close()


# ==============================================================================
# NODE 4: CONTEXT REASONING AGENT
# ==============================================================================


def context_reasoning_node(state: AgentState) -> dict[str, Any]:
    t0 = time.time()
    findings = state.get("visual_findings") or {}
    citations = state.get("citations") or []
    zone = state.get("identified_zone")
    query = state.get("query", "").lower()
    intent = state.get("identified_intent", "")

    uncertainties: list[str] = []
    recommended_actions: list[str] = []
    incident_candidate: dict[str, Any] | None = None
    compliance_status = "informational"

    # 1. Evaluate Visual Compliance if visual findings present
    worker_count = findings.get("worker_count", 0)
    detected_ppe = findings.get("detected_ppe", [])
    missing_ppe = findings.get("missing_ppe", [])

    if worker_count > 0:
        if not zone:
            uncertainties.append(
                "Workplace Zone was not specified in the query or metadata. Policies differ by zone (e.g. Zone A vs Zone B)."
            )

        # Cross-examine against citations
        relevant_policy_text = " ".join([c["passage"].lower() for c in citations])

        # Evaluate missing helmet
        if "helmet" in missing_ppe:
            compliance_status = "potential_violation"
            policy_ref = "Workplace Safety Policy"
            page_ref = 1
            if citations:
                policy_ref = citations[0]["document_name"]
                page_ref = citations[0]["page_number"]

            incident_candidate = {
                "title": f"PPE Violation: Worker without safety helmet {f'in {zone}' if zone else ''}".strip(),
                "category": "PPE Non-Compliance",
                "severity": "high",
                "description": (
                    f"Visual inspection detected {worker_count} worker(s) lacking required head protection (helmet). "
                    f"According to {policy_ref} (Page {page_ref}), safety helmets are mandatory in active work zones."
                ),
                "source_document": policy_ref,
                "page_number": page_ref,
                "policy_reference": f"{policy_ref} - Page {page_ref}",
                "rule_key": "helmet",
            }
            recommended_actions.append("Direct worker to don an approved safety helmet immediately before continuing work.")
            recommended_actions.append("Review area PPE compliance log and confirm proper supervisor sign-off.")

        elif "vest" in missing_ppe:
            compliance_status = "potential_violation"
            policy_ref = citations[0]["document_name"] if citations else "Workplace Safety Policy"
            page_ref = citations[0]["page_number"] if citations else 1

            incident_candidate = {
                "title": f"PPE Warning: Missing high-visibility vest {f'in {zone}' if zone else ''}".strip(),
                "category": "PPE Non-Compliance",
                "severity": "medium",
                "description": f"Visual inspection detected {worker_count} worker(s) without required high-visibility vest.",
                "source_document": policy_ref,
                "page_number": page_ref,
                "policy_reference": f"{policy_ref} - Page {page_ref}",
                "rule_key": "vest",
            }
            recommended_actions.append("Provide a high-visibility safety vest to the worker.")

        elif len(detected_ppe) > 0 and len(missing_ppe) == 0:
            compliance_status = "compliant"
            recommended_actions.append("Worker appears compliant with detected PPE requirements for this view.")
        else:
            compliance_status = "needs_review"
            uncertainties.append("Detection confidence is borderline or partial body occlusion was observed.")
            recommended_actions.append("Conduct an in-person safety check for verification.")

    elif state.get("requires_incident_history"):
        compliance_status = "informational"
        # Check database for recent incidents scoped to active organization
        org_id = state.get("organization_id")
        db = SessionLocal()
        try:
            vq = db.query(Violation).filter(
                Violation.status.in_(["potential_violation", "confirmed_violation"])
            )
            if org_id is not None:
                vq = vq.filter(Violation.organization_id == org_id)
            recent_violations = (
                vq.order_by(Violation.created_at.desc())
                .limit(5)
                .all()
            )
            if recent_violations:
                reasons = [f"{v.rule_name} (Job: {v.job_id[:8]})" for v in recent_violations]
                state["reasoning_summary"] = f"Recent alerts identified: {', '.join(reasons)}."
            else:
                state["reasoning_summary"] = "No recent safety violation alerts recorded in the system."
        finally:
            db.close()
    else:
        # Document QA / Policy Inquiry
        compliance_status = "informational"
        if not citations:
            uncertainties.append("No uploaded safety documents matched the requested query keywords.")
            recommended_actions.append("Upload the relevant facility safety manual or SOP to the Document Library.")

    # Model capability disclosure
    for unc in findings.get("uncertain_items", []):
        uncertainties.append(f"Model limitation: {unc}")

    reasoning_summary = (
        f"Assessed status: {compliance_status}. "
        f"{'Potential violation identified.' if incident_candidate else 'No actionable violation generated.'} "
        f"{len(uncertainties)} uncertainty factor(s) noted."
    )
    _append_trace(state, "context_reasoning", "Context Reasoning", "completed", reasoning_summary, t0)

    return {
        "compliance_status": compliance_status,
        "reasoning_summary": reasoning_summary,
        "uncertainties": uncertainties,
        "recommended_actions": recommended_actions,
        "incident_candidate": incident_candidate,
        "workflow_trace": state["workflow_trace"],
    }


# ==============================================================================
# NODE 5: INCIDENT LOGGER AGENT (WITH HUMAN APPROVAL & DEDUPLICATION)
# ==============================================================================


def incident_logger_node(state: AgentState) -> dict[str, Any]:
    t0 = time.time()
    candidate = state.get("incident_candidate")

    if not candidate:
        _append_trace(state, "incident_logger", "Incident Logger", "skipped", "No incident candidate generated.", t0)
        return {
            "incident_record": None,
            "workflow_trace": state["workflow_trace"],
        }

    db = SessionLocal()
    try:
        org_id = state.get("organization_id")
        # 1. Deduplication Check (strictly scoped to organization)
        rule_key = candidate.get("rule_key", "unknown")
        zone = state.get("identified_zone", "unspecified")
        dedup_seed = f"{org_id}:{rule_key}:{zone}:{state.get('image_filename', 'stream')}"
        dedup_hash = hashlib.sha256(dedup_seed.encode("utf-8")).hexdigest()[:24]

        # Check if identical incident logged recently
        dup_q = db.query(SafetyIncident).filter(SafetyIncident.dedup_hash == dedup_hash)
        if org_id is not None:
            dup_q = dup_q.filter(SafetyIncident.organization_id == org_id)
        recent_existing = dup_q.order_by(SafetyIncident.created_at.desc()).first()

        if recent_existing:
            existing_summary = {
                "id": recent_existing.id,
                "title": recent_existing.title,
                "category": recent_existing.category,
                "severity": recent_existing.severity,
                "status": recent_existing.status,
                "assigned_supervisor": recent_existing.assigned_supervisor,
                "visual_evidence_url": recent_existing.visual_evidence_path,
                "policy_reference": recent_existing.policy_reference,
                "source_document": recent_existing.source_document,
                "page_number": recent_existing.page_number,
                "notification_status": recent_existing.notification_status,
                "created_at": recent_existing.created_at,
            }
            msg = f"Duplicate incident prevented. Linked to existing incident {recent_existing.id}."
            _append_trace(state, "incident_logger", "Incident Logger", "completed", msg, t0)
            return {
                "incident_record": existing_summary,
                "workflow_trace": state["workflow_trace"],
            }

        # 2. Human-in-the-Loop Approval Decision
        # If auto_approve_incident is True -> mark "logged", else -> "awaiting_approval"
        initial_status = "logged" if state.get("auto_approve_incident") else "awaiting_approval"

        incident_id = f"INC-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
        supervisor_email = settings.supervisor_email
        if org_id is not None:
            org_row = db.get(Organization, org_id)
            if org_row and org_row.preferences_json:
                try:
                    prefs = json.loads(org_row.preferences_json)
                    if prefs.get("supervisor_email"):
                        supervisor_email = str(prefs["supervisor_email"])
                except Exception:
                    pass
            elif org_row and org_row.contact_email:
                supervisor_email = org_row.contact_email

        audit_entry = {
            "action": "generated_by_agent",
            "timestamp": _utcnow().isoformat(),
            "status": initial_status,
            "rule_key": rule_key,
            "auto_approved": bool(state.get("auto_approve_incident")),
        }

        incident = SafetyIncident(
            id=incident_id,
            organization_id=org_id,
            conversation_id=state.get("conversation_id"),
            title=candidate.get("title", "Workplace Safety Incident"),
            description=candidate.get("description", ""),
            category=candidate.get("category", "PPE Non-Compliance"),
            severity=candidate.get("severity", "high"),
            status=initial_status,
            dedup_hash=dedup_hash,
            assigned_supervisor=supervisor_email,
            visual_evidence_path=state.get("visual_evidence_url"),
            policy_reference=candidate.get("policy_reference"),
            source_document=candidate.get("source_document"),
            page_number=candidate.get("page_number"),
            notification_status="pending",
            audit_trail_json=json.dumps([audit_entry]),
            created_at=_utcnow(),
        )
        db.add(incident)
        db.commit()
        db.refresh(incident)

        record = {
            "id": incident.id,
            "title": incident.title,
            "description": incident.description,
            "category": incident.category,
            "severity": incident.severity,
            "status": incident.status,
            "assigned_supervisor": incident.assigned_supervisor,
            "visual_evidence_url": incident.visual_evidence_path,
            "policy_reference": incident.policy_reference,
            "source_document": incident.source_document,
            "page_number": incident.page_number,
            "notification_status": incident.notification_status,
            "created_at": incident.created_at,
        }

        trace_status = "completed" if initial_status == "logged" else "awaiting_approval"
        msg = f"Created incident {incident.id} (Status: {initial_status}). Assigned to {supervisor_email}."
        _append_trace(state, "incident_logger", "Incident Logger", trace_status, msg, t0)

        return {
            "incident_record": record,
            "workflow_trace": state["workflow_trace"],
        }
    except Exception as exc:
        db.rollback()
        logger.exception("Failed to log incident: %s", exc)
        _append_trace(state, "incident_logger", "Incident Logger", "failed", f"Database error: {exc}", t0)
        return {
            "incident_record": None,
            "workflow_trace": state["workflow_trace"],
        }
    finally:
        db.close()


# ==============================================================================
# NODE 6: SUPERVISOR ALERT AGENT
# ==============================================================================


def supervisor_alert_node(state: AgentState) -> dict[str, Any]:
    t0 = time.time()
    record = state.get("incident_record")

    if not record:
        _append_trace(state, "supervisor_alert", "Supervisor Alert", "skipped", "No incident to notify on.", t0)
        return {
            "notification_record": None,
            "workflow_trace": state["workflow_trace"],
        }

    # Only send notification if incident is logged (or auto-approved)
    if record.get("status") == "awaiting_approval":
        _append_trace(
            state,
            "supervisor_alert",
            "Supervisor Alert",
            "awaiting_approval",
            f"Notification on hold pending human approval of incident {record['id']}.",
            t0,
        )
        return {
            "notification_record": {
                "status": "awaiting_approval",
                "recipient": settings.supervisor_email,
                "message": "Awaiting human approval before dispatch.",
            },
            "workflow_trace": state["workflow_trace"],
        }

    db = SessionLocal()
    try:
        incident_id = record["id"]
        recipient = record.get("assigned_supervisor") or settings.supervisor_email
        subject = f"[SAFETY ALERT] {record.get('title', 'Safety Incident')} ({record.get('severity', 'high').upper()})"

        body_text = (
            f"AEGIS SIGHT WORKPLACE SAFETY ALERT\n\n"
            f"Incident ID: {incident_id}\n"
            f"Severity: {record.get('severity', 'HIGH').upper()}\n"
            f"Category: {record.get('category', 'PPE')}\n"
            f"Description: {record.get('description')}\n"
            f"Policy Reference: {record.get('policy_reference', 'General Safety Standards')}\n"
            f"Evidence: {record.get('visual_evidence_url', 'None')}\n\n"
            f"Timestamp: {_utcnow().isoformat()}\n"
            f"This is an automated safety alert from Aegis Sight VisionDesk Agent.\n"
        )

        notification_status = "logged_dev"
        error_msg = None

        if settings.smtp_host and settings.smtp_user and settings.smtp_from:
            try:
                import smtplib
                from email.mime.text import MIMEText

                msg = MIMEText(body_text)
                msg["Subject"] = subject
                msg["From"] = settings.smtp_from
                msg["To"] = recipient

                with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as s:
                    if settings.smtp_use_tls:
                        s.starttls()
                    if settings.smtp_password:
                        s.login(settings.smtp_user, settings.smtp_password)
                    s.sendmail(settings.smtp_from, [recipient], msg.as_string())
                notification_status = "sent"
                logger.info("Sent supervisor email for incident %s to %s", incident_id, recipient)
            except Exception as exc:
                notification_status = "failed"
                error_msg = str(exc)
                logger.warning("SMTP supervisor alert failed for %s: %s", incident_id, exc)
        else:
            # Development Mode: Safe logging fallback without real SMTP
            notification_status = "logged_dev"
            logger.info("[DEV SUPERVISOR ALERT] %s -> Recipient: %s\n%s", subject, recipient, body_text)

        # Update Incident Notification Status
        inc = db.get(SafetyIncident, incident_id)
        if inc:
            inc.notification_status = notification_status
            db.commit()

        # Save Notification Record
        notif = SupervisorNotification(
            incident_id=incident_id,
            recipient=recipient,
            subject=subject,
            status=notification_status,
            error_message=error_msg,
            details_json=json.dumps({"body": body_text}),
            sent_at=_utcnow(),
        )
        db.add(notif)
        db.commit()

        status_label = "completed" if notification_status in ("sent", "logged_dev") else "failed"
        log_msg = f"Alert status: {notification_status} for recipient {recipient}."
        _append_trace(state, "supervisor_alert", "Supervisor Alert", status_label, log_msg, t0)

        return {
            "notification_record": {
                "id": notif.id,
                "incident_id": incident_id,
                "recipient": recipient,
                "status": notification_status,
                "error_message": error_msg,
            },
            "workflow_trace": state["workflow_trace"],
        }
    finally:
        db.close()


# ==============================================================================
# NODE 7: RESPONSE GENERATOR AGENT
# ==============================================================================


def response_generator_node(state: AgentState) -> dict[str, Any]:
    t0 = time.time()
    query = state.get("query", "").strip()
    findings = state.get("visual_findings") or {}
    citations = list(state.get("citations") or [])
    candidate = state.get("incident_candidate")
    incident_record = state.get("incident_record")
    uncertainties = state.get("uncertainties") or []
    recommended_actions = state.get("recommended_actions") or []
    compliance_status = state.get("compliance_status", "informational")
    zone = state.get("identified_zone")

    passages_for_llm = [
        {
            "document_id": c.get("document_id", ""),
            "document_name": c.get("document_name", ""),
            "page_number": c.get("page_number", 1),
            "passage": c.get("passage", ""),
            "similarity_score": c.get("relevance_score", 0.0),
        }
        for c in citations
    ]

    # Generate Grounded Workplace Safety Officer Response
    paragraphs: list[str] = []

    # 1. Executive Answer
    worker_count = findings.get("worker_count", 0)
    detected_ppe = findings.get("detected_ppe", [])
    missing_ppe = findings.get("missing_ppe", [])

    if worker_count > 0:
        if missing_ppe:
            missing_str = ", ".join(missing_ppe)
            paragraphs.append(
                f"**Visual Assessment:** The uploaded image shows {worker_count} worker(s) without detected **{missing_str}**. "
                f"Visible PPE detected includes: {', '.join(detected_ppe) if detected_ppe else 'None'}."
            )
        else:
            paragraphs.append(
                f"**Visual Assessment:** The worker(s) in this image appear to be wearing standard PPE: {', '.join(detected_ppe)}. "
                f"No obvious PPE non-compliance was flagged for this view."
            )

        # Grounded Policy Standard for visual inspection
        if citations:
            grounded_policy = generate_grounded_answer(query, passages_for_llm)
            if grounded_policy and grounded_policy != FALLBACK_INSUFFICIENT_EVIDENCE:
                paragraphs.append(f"**Safety Policy Assessment:** {grounded_policy}")
            else:
                top_c = citations[0]
                paragraphs.append(
                    f"**Policy Standard ({top_c['document_name']}, Page {top_c['page_number']}):**\n"
                    f"> \"{top_c['passage']}\""
                )
    elif state.get("requires_incident_history"):
        paragraphs.append(
            f"**Historical Incident Analysis:** {state.get('reasoning_summary', 'Reviewing recent workplace safety alerts.')}"
        )
        if citations:
            grounded_policy = generate_grounded_answer(query, passages_for_llm)
            if grounded_policy and grounded_policy != FALLBACK_INSUFFICIENT_EVIDENCE:
                paragraphs.append(f"**Safety Policy Assessment:** {grounded_policy}")
    else:
        # Document QA / Policy Inquiry
        if not citations:
            paragraphs.append(FALLBACK_INSUFFICIENT_EVIDENCE)
        else:
            grounded_answer = generate_grounded_answer(query, passages_for_llm)
            if grounded_answer == FALLBACK_INSUFFICIENT_EVIDENCE:
                paragraphs.append(FALLBACK_INSUFFICIENT_EVIDENCE)
                citations = []
            else:
                paragraphs.append(grounded_answer)

    # 2. Grounded Conclusion & Compliance Status
    if compliance_status == "potential_violation" and candidate:
        paragraphs.append(
            f"**Compliance Finding:** This constitutes a **Potential PPE Violation** under facility safety standards. "
            f"{candidate.get('description')}"
        )
    elif compliance_status == "compliant" and worker_count > 0:
        paragraphs.append(
            "**Compliance Finding:** The visual evidence aligns with facility baseline safety requirements."
        )

    # 3. Incident Management Status
    if incident_record:
        inc_id = incident_record["id"]
        inc_status = incident_record["status"]
        if inc_status == "awaiting_approval":
            paragraphs.append(
                f"**Workflow Action:** Incident candidate **{inc_id}** has been prepared and is currently **awaiting supervisor/user approval**. "
                f"You can review and approve it using the button in the Active Workflows panel."
            )
        elif inc_status == "logged":
            paragraphs.append(
                f"**Workflow Action:** Incident **{inc_id}** has been logged in the audit database. "
                f"Supervisor notification status: `{incident_record.get('notification_status', 'pending')}`."
            )

    # 4. Model Uncertainties and Boundaries (only when not pure insufficient-evidence)
    if uncertainties and paragraphs != [FALLBACK_INSUFFICIENT_EVIDENCE]:
        unc_bullets = "\n".join([f"- {u}" for u in uncertainties])
        paragraphs.append(f"**Uncertainty & Detection Boundaries:**\n{unc_bullets}")

    # 5. Corrective Actions (only when not pure insufficient-evidence)
    if recommended_actions and paragraphs != [FALLBACK_INSUFFICIENT_EVIDENCE]:
        action_bullets = "\n".join([f"{i+1}. {a}" for i, a in enumerate(recommended_actions)])
        paragraphs.append(f"**Recommended Corrective Actions:**\n{action_bullets}")

    final_answer = "\n\n".join(paragraphs)

    _append_trace(state, "response_generator", "Response Generator", "completed", "Generated grounded multimodal response.", t0)

    # Save to database if conversation_id provided
    db = SessionLocal()
    try:
        conv_id = state.get("conversation_id")
        user_id = state.get("user_id")

        if conv_id and user_id:
            # Check or create conversation
            conv = db.get(AgentConversation, conv_id)
            if not conv:
                conv = AgentConversation(
                    id=conv_id,
                    organization_id=state.get("organization_id"),
                    user_id=user_id,
                    title=query[:60] or "Safety Inspection",
                    created_at=_utcnow(),
                    updated_at=_utcnow(),
                )
                db.add(conv)
                db.commit()
            else:
                conv.updated_at = _utcnow()
                db.commit()

            # Save Agent Message
            msg_id = str(uuid.uuid4())
            agent_msg = AgentMessage(
                id=msg_id,
                conversation_id=conv_id,
                sender="agent",
                text=final_answer,
                image_url=state.get("image_url"),
                evidence_url=state.get("visual_evidence_url"),
                citations_json=json.dumps(citations),
                visual_findings_json=json.dumps(findings),
                workflow_trace_json=json.dumps(state.get("workflow_trace", [])),
                created_at=_utcnow(),
            )
            db.add(agent_msg)
            db.commit()
    except Exception as exc:
        db.rollback()
        logger.warning("Could not persist agent message: %s", exc)
    finally:
        db.close()

    return {
        "final_answer": final_answer,
        "citations": citations,
        "workflow_trace": state["workflow_trace"],
    }
