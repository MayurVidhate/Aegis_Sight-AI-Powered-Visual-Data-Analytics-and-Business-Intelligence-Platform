from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.deps import detector_from_app
from app.models import DetectionJob, Violation
from app.schemas import DetectionOut, EvidenceOut, JobDetail, JobSummary, ViolationOut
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
        evidence_url=media_url(row.evidence_path),
        notes=row.notes,
        created_at=row.created_at,
        reviewed_at=row.reviewed_at,
        original_filename=row.job.original_filename if row.job else None,
    )


@router.post("", response_model=JobSummary)
async def create_job(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    detector: Detector = Depends(detector_from_app),
):
    settings_row = get_or_create_settings(db)
    dest, original, media_type = save_upload(file, settings_row.max_upload_mb)
    job = DetectionJob(
        id=str(uuid.uuid4()),
        media_type=media_type,
        original_filename=original,
        stored_path=str(dest),
        status="pending",
        created_at=datetime.now(timezone.utc),
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    background.add_task(process_job, job.id, detector)
    return to_summary(job)


@router.get("", response_model=list[JobSummary])
def list_jobs(
    status: str | None = Query(default=None),
    media_type: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    q = db.query(DetectionJob).order_by(DetectionJob.created_at.desc())
    if status:
        q = q.filter(DetectionJob.status == status)
    if media_type:
        q = q.filter(DetectionJob.media_type == media_type)
    jobs = q.all()
    return [to_summary(job, _status_counts(db, job.id)) for job in jobs]


@router.get("/{job_id}", response_model=JobDetail)
def get_job(job_id: str, db: Session = Depends(get_db)):
    job = (
        db.query(DetectionJob)
        .options(
            selectinload(DetectionJob.detections),
            selectinload(DetectionJob.violations),
            selectinload(DetectionJob.evidence),
        )
        .filter(DetectionJob.id == job_id)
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
                url=media_url(item.annotated_path) or "",
            )
            for item in sorted(job.evidence, key=lambda e: e.frame_index)
        ],
    )
