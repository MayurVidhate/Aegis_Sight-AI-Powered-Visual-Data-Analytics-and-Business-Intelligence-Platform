from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.deps import detector_from_app
from app.models import (
    Detection,
    DetectionJob,
    ExtractedSafetyItem,
    SafetyDocument,
    SafetyRule,
    SearchQueryLog,
    Violation,
)
from app.routers.jobs import to_summary, to_violation
from app.routers.settings import build_model_status
from app.schemas import DashboardStats, DocumentAnalytics
from app.services.detector import Detector
from app.services.storage import get_or_create_settings

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardStats)
def dashboard(db: Session = Depends(get_db), detector: Detector = Depends(detector_from_app)):
    settings_row = get_or_create_settings(db)
    rules = db.query(SafetyRule).all()
    model = build_model_status(detector, settings_row.model_path, rules)

    def count_jobs(status: str | None = None) -> int:
        q = db.query(func.count(DetectionJob.id))
        if status:
            q = q.filter(DetectionJob.status == status)
        return int(q.scalar() or 0)

    def count_violations(status: str) -> int:
        return int(db.query(func.count(Violation.id)).filter(Violation.status == status).scalar() or 0)

    start = datetime.now(timezone.utc) - timedelta(days=6)
    day_rows = (
        db.query(func.date(DetectionJob.created_at), func.count(DetectionJob.id))
        .filter(DetectionJob.created_at >= start)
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
        .group_by(Violation.rule_key)
        .all()
    )
    violations_by_category = [
        {"category": str(category or "unknown"), "count": int(total)}
        for category, total in category_rows
    ]

    violation_day_rows = (
        db.query(func.date(Violation.created_at), func.count(Violation.id))
        .filter(Violation.created_at >= start)
        .group_by(func.date(Violation.created_at))
        .all()
    )
    violation_day_map = {
        str(day): int(total) for day, total in violation_day_rows
    }
    violations_by_day = []
    for offset in range(6, -1, -1):
        day = (datetime.now(timezone.utc) - timedelta(days=offset)).date().isoformat()
        violations_by_day.append({
            "date": day,
            "violations": violation_day_map.get(day, 0),
        })
    violations_by_status = [{"status": key, "count": count_violations(key)} for key in status_keys]

    recent_jobs = db.query(DetectionJob).order_by(DetectionJob.created_at.desc()).limit(8).all()
    recent_violations = (
        db.query(Violation)
        .options(selectinload(Violation.job))
        .order_by(Violation.created_at.desc())
        .limit(10)
        .all()
    )

    # Document intelligence real analytics
    total_docs = db.query(func.count(SafetyDocument.id)).scalar() or 0
    processed_docs = (
        db.query(func.count(SafetyDocument.id)).filter(SafetyDocument.status == "processed").scalar() or 0
    )
    processing_docs = (
        db.query(func.count(SafetyDocument.id))
        .filter(SafetyDocument.status.in_(["uploaded", "processing"]))
        .scalar()
        or 0
    )
    failed_docs = (
        db.query(func.count(SafetyDocument.id)).filter(SafetyDocument.status == "failed").scalar() or 0
    )
    extracted_rules = (
        db.query(func.count(ExtractedSafetyItem.id))
        .filter(ExtractedSafetyItem.category.in_(["safety_rules", "compliance_requirements", "ppe_requirements"]))
        .scalar()
        or 0
    )
    extracted_hazards = (
        db.query(func.count(ExtractedSafetyItem.id))
        .filter(ExtractedSafetyItem.category.in_(["workplace_hazards", "safety_violations", "inspection_findings"]))
        .scalar()
        or 0
    )
    search_queries = db.query(func.count(SearchQueryLog.id)).scalar() or 0

    document_intelligence = DocumentAnalytics(
        total_documents=int(total_docs),
        processed_documents=int(processed_docs),
        processing_documents=int(processing_docs),
        uploaded_documents=int(total_docs - processed_docs - failed_docs),
        failed_documents=int(failed_docs),
        extracted_safety_rules=int(extracted_rules),
        extracted_hazards=int(extracted_hazards),
        search_queries=int(search_queries),
    )

    return DashboardStats(
        total_jobs=count_jobs(),
        completed_jobs=count_jobs("completed"),
        failed_jobs=count_jobs("failed"),
        processing_jobs=count_jobs("processing") + count_jobs("pending"),
        total_detections=int(db.query(func.count(Detection.id)).scalar() or 0),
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
    )
