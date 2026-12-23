from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.deps import OrgContext, detector_from_app, require_permission
from app.models import DetectionJob, Violation
from app.permissions import PERM_JOBS_CREATE, PERM_JOBS_READ
from app.schemas import DetectionOut, EvidenceOut, JobDetail, JobSummary, ViolationOut
from app.services.audit import log_activity
from app.services.detector import Detector
from app.services.pipeline import process_job
from app.services.storage import get_or_create_settings, media_url, save_upload

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


def _status_counts(db: Session, job_id: str) -> dict[str, int]:
    rows = (
        db.query(Violation.status, func.count(Violation.id))
        .filter(Violation.job_id == job_id)
        .group_by(Violation.status)
        .all()
    )
    return {status: count for status, count in rows}


def to_summary(job: DetectionJob, counts: dict[str, int] | None = None) -> JobSummary:
    counts = counts or {}
    return JobSummary(
        id=job.id,
        media_type=job.media_type,
        original_filename=job.original_filename,
        status=job.status,
        error_message=job.error_message,
        frame_count=job.frame_count,
        detection_count=job.detection_count,
        violation_count=job.violation_count,
        created_at=job.created_at,
        completed_at=job.completed_at,
        potential_count=counts.get("potential_violation", 0),
        confirmed_count=counts.get("confirmed_violation", 0),
        needs_review_count=counts.get("needs_review", 0),
    )


def to_violation(row: Violation) -> ViolationOut:
    org_id = row.organization_id if row.organization_id is not None else (row.job.organization_id if row.job else None)
    return ViolationOut(
        id=row.id,
        job_id=row.job_id,
        rule_id=row.rule_id,
        rule_name=row.rule_name,
        rule_key=row.rule_key,
        status=row.status,
        reason=row.reason,
        frame_index=row.frame_index,
        timestamp_ms=row.timestamp_ms,
        evidence_url=media_url(row.evidence_path, organization_id=org_id),
        notes=row.notes,
        created_at=row.created_at,
        reviewed_at=row.reviewed_at,
        original_filename=row.job.original_filename if row.job else None,
    )


@router.post("", response_model=JobSummary)
async def create_job(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    ctx: OrgContext = Depends(require_permission(PERM_JOBS_CREATE)),
    db: Session = Depends(get_db),
    detector: Detector = Depends(detector_from_app),
):
    settings_row = get_or_create_settings(db, organization_id=ctx.organization_id)
    dest, original, media_type = save_upload(
        file, settings_row.max_upload_mb, organization_id=ctx.organization_id
    )
    job = DetectionJob(
        id=str(uuid.uuid4()),
        organization_id=ctx.organization_id,
        created_by=ctx.user.id,
        media_type=media_type,
        original_filename=original,
        stored_path=str(dest),
        status="pending",
        created_at=datetime.now(timezone.utc),
    )
    db.add(job)
    db.flush()
    log_activity(
        db,
        action="ppe_analysis_created",
        organization_id=ctx.organization_id,
        user_id=ctx.user.id,
        resource_type="job",
        resource_id=job.id,
        description=f"Started {media_type} PPE analysis for '{original}'.",
    )
    db.commit()
    db.refresh(job)
    background.add_task(process_job, job.id, detector)
    return to_summary(job)


@router.get("", response_model=list[JobSummary])
def list_jobs(
    status: str | None = Query(default=None),
    media_type: str | None = Query(default=None),
    ctx: OrgContext = Depends(require_permission(PERM_JOBS_READ)),
    db: Session = Depends(get_db),
):
    q = (
        db.query(DetectionJob)
        .filter(DetectionJob.organization_id == ctx.organization_id)
        .order_by(DetectionJob.created_at.desc())
    )
    if status:
        q = q.filter(DetectionJob.status == status)
    if media_type:
        q = q.filter(DetectionJob.media_type == media_type)
    jobs = q.all()
    return [to_summary(job, _status_counts(db, job.id)) for job in jobs]


@router.get("/{job_id}", response_model=JobDetail)
def get_job(
    job_id: str,
    ctx: OrgContext = Depends(require_permission(PERM_JOBS_READ)),
    db: Session = Depends(get_db),
):
    job = (
        db.query(DetectionJob)
        .options(
            selectinload(DetectionJob.detections),
            selectinload(DetectionJob.violations),
            selectinload(DetectionJob.evidence),
        )
        .filter(
            DetectionJob.id == job_id,
            DetectionJob.organization_id == ctx.organization_id,
        )
        .first()
    )
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    counts = _status_counts(db, job.id)
    summary = to_summary(job, counts)
    classes: list[str] = []
    if job.model_classes:
        try:
            classes = json.loads(job.model_classes)
        except json.JSONDecodeError:
            classes = []
    return JobDetail(
        **summary.model_dump(),
        model_path=job.model_path,
        model_classes=classes,
        detections=[
            DetectionOut(
                id=item.id,
                frame_index=item.frame_index,
                timestamp_ms=item.timestamp_ms,
                class_name=item.class_name,
                confidence=item.confidence,
                x1=item.x1,
                y1=item.y1,
                x2=item.x2,
                y2=item.y2,
            )
            for item in sorted(job.detections, key=lambda d: (d.frame_index, d.id))
        ],
        violations=[to_violation(item) for item in sorted(job.violations, key=lambda v: (v.frame_index, v.id))],
        evidence=[
            EvidenceOut(
                id=item.id,
                frame_index=item.frame_index,
                timestamp_ms=item.timestamp_ms,
                url=media_url(item.annotated_path, organization_id=job.organization_id) or "",
            )
            for item in sorted(job.evidence, key=lambda e: e.frame_index)
        ],
    )
