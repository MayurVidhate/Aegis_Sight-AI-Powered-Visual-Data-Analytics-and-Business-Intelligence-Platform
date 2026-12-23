from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.deps import OrgContext, detector_from_app, require_permission
from app.models import (
    Detection,
    DetectionJob,
    ExtractedSafetyItem,
    SafetyDocument,
    SafetyIncident,
    SearchQueryLog,
    Violation,
)
from app.permissions import PERM_DASHBOARD_READ
from app.routers.jobs import to_summary, to_violation
from app.routers.settings import build_model_status
from app.schemas import DashboardStats, DocumentAnalytics, IncidentAnalytics
from app.services.detector import Detector
from app.services.storage import ensure_org_rules, get_or_create_settings

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardStats)
def dashboard(
    ctx: OrgContext = Depends(require_permission(PERM_DASHBOARD_READ)),
    db: Session = Depends(get_db),
    detector: Detector = Depends(detector_from_app),
):
    org_id = ctx.organization_id
    settings_row = get_or_create_settings(db, organization_id=org_id)
    rules = ensure_org_rules(db, org_id)
    model = build_model_status(detector, settings_row.model_path, rules)

    def count_jobs(status: str | None = None) -> int:
        q = db.query(func.count(DetectionJob.id)).filter(DetectionJob.organization_id == org_id)
        if status:
            q = q.filter(DetectionJob.status == status)
        return int(q.scalar() or 0)

    def count_violations(status: str) -> int:
        return int(
            db.query(func.count(Violation.id))
            .filter(Violation.organization_id == org_id, Violation.status == status)
            .scalar()
            or 0
        )

    start = datetime.now(timezone.utc) - timedelta(days=6)
    day_rows = (
        db.query(func.date(DetectionJob.created_at), func.count(DetectionJob.id))
        .filter(DetectionJob.organization_id == org_id, DetectionJob.created_at >= start)
        .group_by(func.date(DetectionJob.created_at))
        .all()
    )
    by_day_map = {str(day): int(total) for day, total in day_rows}
    jobs_by_day = []
    for offset in range(6, -1, -1):
        day = (datetime.now(timezone.utc) - timedelta(days=offset)).date().isoformat()
        jobs_by_day.append({"date": day, "jobs": by_day_map.get(day, 0)})

    status_keys = ["potential_violation", "needs_review", "confirmed_violation", "cleared"]

    category_rows = (
        db.query(Violation.rule_key, func.count(Violation.id))
        .filter(Violation.organization_id == org_id)
        .group_by(Violation.rule_key)
        .all()
    )
    violations_by_category = [
        {"category": str(category or "unknown"), "count": int(total)}
        for category, total in category_rows
    ]

    violation_day_rows = (
        db.query(func.date(Violation.created_at), func.count(Violation.id))
        .filter(Violation.organization_id == org_id, Violation.created_at >= start)
        .group_by(func.date(Violation.created_at))
        .all()
    )
    violation_day_map = {str(day): int(total) for day, total in violation_day_rows}
    violations_by_day = []
    for offset in range(6, -1, -1):
        day = (datetime.now(timezone.utc) - timedelta(days=offset)).date().isoformat()
        violations_by_day.append({"date": day, "violations": violation_day_map.get(day, 0)})
    violations_by_status = [{"status": key, "count": count_violations(key)} for key in status_keys]

    recent_jobs = (
        db.query(DetectionJob)
        .filter(DetectionJob.organization_id == org_id)
        .order_by(DetectionJob.created_at.desc())
        .limit(8)
        .all()
    )
    recent_violations = (
        db.query(Violation)
        .options(selectinload(Violation.job))
        .filter(Violation.organization_id == org_id)
        .order_by(Violation.created_at.desc())
        .limit(10)
        .all()
    )

    total_detections = int(
        db.query(func.count(Detection.id))
        .join(DetectionJob, Detection.job_id == DetectionJob.id)
        .filter(DetectionJob.organization_id == org_id)
        .scalar()
        or 0
    )

    # Document intelligence scoped to organization
    total_docs = (
        db.query(func.count(SafetyDocument.id))
        .filter(SafetyDocument.organization_id == org_id)
        .scalar()
        or 0
    )
    processed_docs = (
        db.query(func.count(SafetyDocument.id))
        .filter(SafetyDocument.organization_id == org_id, SafetyDocument.status == "processed")
        .scalar()
        or 0
    )
    processing_docs = (
        db.query(func.count(SafetyDocument.id))
        .filter(
            SafetyDocument.organization_id == org_id,
            SafetyDocument.status.in_(["uploaded", "processing"]),
        )
        .scalar()
        or 0
    )
    failed_docs = (
        db.query(func.count(SafetyDocument.id))
        .filter(SafetyDocument.organization_id == org_id, SafetyDocument.status == "failed")
        .scalar()
        or 0
    )
    extracted_rules = (
        db.query(func.count(ExtractedSafetyItem.id))
        .join(SafetyDocument, ExtractedSafetyItem.document_id == SafetyDocument.id)
        .filter(
            SafetyDocument.organization_id == org_id,
            ExtractedSafetyItem.category.in_(["safety_rules", "compliance_requirements", "ppe_requirements"]),
        )
        .scalar()
        or 0
    )
    extracted_hazards = (
        db.query(func.count(ExtractedSafetyItem.id))
        .join(SafetyDocument, ExtractedSafetyItem.document_id == SafetyDocument.id)
        .filter(
            SafetyDocument.organization_id == org_id,
            ExtractedSafetyItem.category.in_(["workplace_hazards", "safety_violations", "inspection_findings"]),
        )
        .scalar()
        or 0
    )
    search_queries = (
        db.query(func.count(SearchQueryLog.id))
        .filter(SearchQueryLog.organization_id == org_id)
        .scalar()
        or 0
    )

    document_intelligence = DocumentAnalytics(
        total_documents=int(total_docs),
        processed_documents=int(processed_docs),
        processing_documents=int(processing_docs),
        uploaded_documents=int(max(0, total_docs - processed_docs - failed_docs)),
        failed_documents=int(failed_docs),
        extracted_safety_rules=int(extracted_rules),
        extracted_hazards=int(extracted_hazards),
        search_queries=int(search_queries),
    )

    # Incident management analytics scoped to organization
    total_incidents = int(
        db.query(func.count(SafetyIncident.id))
        .filter(SafetyIncident.organization_id == org_id)
        .scalar()
        or 0
    )
    awaiting_approval_incidents = int(
        db.query(func.count(SafetyIncident.id))
        .filter(SafetyIncident.organization_id == org_id, SafetyIncident.status == "awaiting_approval")
        .scalar()
        or 0
    )
    logged_incidents = int(
        db.query(func.count(SafetyIncident.id))
        .filter(SafetyIncident.organization_id == org_id, SafetyIncident.status == "logged")
        .scalar()
        or 0
    )

    incident_status_rows = (
        db.query(SafetyIncident.status, func.count(SafetyIncident.id))
        .filter(SafetyIncident.organization_id == org_id)
        .group_by(SafetyIncident.status)
        .all()
    )
    incidents_by_status = [
        {"status": str(status or "unknown"), "count": int(total)}
        for status, total in incident_status_rows
    ]

    incident_severity_rows = (
        db.query(SafetyIncident.severity, func.count(SafetyIncident.id))
        .filter(SafetyIncident.organization_id == org_id)
        .group_by(SafetyIncident.severity)
        .all()
    )
    incidents_by_severity = [
        {"severity": str(severity or "unknown"), "count": int(total)}
        for severity, total in incident_severity_rows
    ]

    incident_category_rows = (
        db.query(SafetyIncident.category, func.count(SafetyIncident.id))
        .filter(SafetyIncident.organization_id == org_id)
        .group_by(SafetyIncident.category)
        .all()
    )
    incidents_by_category = [
        {"category": str(category or "unknown"), "count": int(total)}
        for category, total in incident_category_rows
    ]

    incident_day_rows = (
        db.query(func.date(SafetyIncident.created_at), func.count(SafetyIncident.id))
        .filter(SafetyIncident.organization_id == org_id, SafetyIncident.created_at >= start)
        .group_by(func.date(SafetyIncident.created_at))
        .all()
    )
    incident_day_map = {str(day): int(total) for day, total in incident_day_rows}
    incidents_by_day = []
    for offset in range(6, -1, -1):
        day = (datetime.now(timezone.utc) - timedelta(days=offset)).date().isoformat()
        incidents_by_day.append({"date": day, "incidents": incident_day_map.get(day, 0)})

    notification_rows = (
        db.query(SafetyIncident.notification_status, func.count(SafetyIncident.id))
        .filter(SafetyIncident.organization_id == org_id)
        .group_by(SafetyIncident.notification_status)
        .all()
    )
    notification_outcomes = [
        {"status": str(status or "unknown"), "count": int(total)}
        for status, total in notification_rows
    ]

    incident_intelligence = IncidentAnalytics(
        total_incidents=total_incidents,
        awaiting_approval_incidents=awaiting_approval_incidents,
        logged_incidents=logged_incidents,
        incidents_by_status=incidents_by_status,
        incidents_by_severity=incidents_by_severity,
        incidents_by_category=incidents_by_category,
        incidents_by_day=incidents_by_day,
        notification_outcomes=notification_outcomes,
    )

    return DashboardStats(
        total_jobs=count_jobs(),
        completed_jobs=count_jobs("completed"),
        failed_jobs=count_jobs("failed"),
        processing_jobs=count_jobs("processing") + count_jobs("pending"),
        total_detections=total_detections,
        potential_violations=count_violations("potential_violation"),
        confirmed_violations=count_violations("confirmed_violation"),
        needs_review=count_violations("needs_review"),
        cleared=count_violations("cleared"),
        model=model,
        jobs_by_day=jobs_by_day,
        violations_by_status=violations_by_status,
        violations_by_category=violations_by_category,
        violations_by_day=violations_by_day,
        recent_jobs=[to_summary(job) for job in recent_jobs],
        recent_violations=[to_violation(row) for row in recent_violations],
        document_intelligence=document_intelligence,
        incident_intelligence=incident_intelligence,
    )
