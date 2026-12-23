from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import cv2
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import Detection, DetectionJob, EvidenceFrame, SafetyRule, Violation
from app.services.annotate import annotate_frame
from app.services.detector import Detector
from app.services.rules import evaluate_frame
from fastapi import HTTPException

from app.services.storage import ensure_org_rules, get_or_create_settings, result_path, validate_model_path


def process_job(job_id: str, detector: Detector) -> None:
    db = SessionLocal()
    try:
        job = db.get(DetectionJob, job_id)
        if not job:
            return
        job.status = "processing"
        db.commit()
        settings_row = get_or_create_settings(db, organization_id=job.organization_id)
        try:
            safe_model_path = validate_model_path(settings_row.model_path, job.organization_id)
        except HTTPException as exc:
            job.status = "failed"
            job.error_message = str(exc.detail)
            job.completed_at = datetime.now(timezone.utc)
            db.commit()
            return
        info = detector.status(safe_model_path)
        job.model_path = safe_model_path
        job.model_classes = json.dumps(info.class_names)
        if not info.ready:
            job.status = "failed"
            job.error_message = info.message
            job.completed_at = datetime.now(timezone.utc)
            db.commit()
            return
        if job.organization_id is not None:
            rules = ensure_org_rules(db, job.organization_id)
        else:
            rules = db.query(SafetyRule).all()
        source = Path(job.stored_path)
        if job.media_type == "image":
            _process_image(db, detector, job, source, settings_row, rules, info.class_names)
        else:
            _process_video(db, detector, job, source, settings_row, rules, info.class_names)
        job.status = "completed"
        job.completed_at = datetime.now(timezone.utc)
        db.flush()
        job.detection_count = db.query(Detection).filter(Detection.job_id == job.id).count()
        job.violation_count = db.query(Violation).filter(Violation.job_id == job.id).count()
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        job = db.get(DetectionJob, job_id)
        if job:
            job.status = "failed"
            job.error_message = str(exc)
            job.completed_at = datetime.now(timezone.utc)
            db.commit()
    finally:
        db.close()


def _save_frame_outputs(
    db: Session,
    detector: Detector,
    job: DetectionJob,
    image_bgr,
    settings_row,
    rules: list[SafetyRule],
    model_classes: list[str],
    frame_index: int,
    timestamp_ms: int,
) -> None:
    boxes = detector.predict(
        image_bgr,
        job.model_path or settings_row.model_path,
        settings_row.confidence_threshold,
        settings_row.iou_threshold,
    )
    for box in boxes:
        box.frame_index = frame_index
        box.timestamp_ms = timestamp_ms
        db.add(
            Detection(
                job_id=job.id,
                frame_index=frame_index,
                timestamp_ms=timestamp_ms,
                class_name=box.class_name,
                confidence=box.confidence,
                x1=box.x1,
                y1=box.y1,
                x2=box.x2,
                y2=box.y2,
            )
        )
    drafts = evaluate_frame(boxes, rules, model_classes, frame_index, timestamp_ms)
    annotated = annotate_frame(image_bgr, boxes, drafts)
    out = result_path(job.id, frame_index, organization_id=job.organization_id)
    cv2.imwrite(str(out), annotated)
    db.add(
        EvidenceFrame(
            job_id=job.id,
            frame_index=frame_index,
            timestamp_ms=timestamp_ms,
            annotated_path=str(out),
        )
    )
    for draft in drafts:
        db.add(
            Violation(
                organization_id=job.organization_id,
                job_id=job.id,
                rule_id=draft.rule_id,
                rule_name=draft.rule_name,
                rule_key=draft.rule_key,
                status=draft.status,
                reason=draft.reason,
                frame_index=frame_index,
                timestamp_ms=timestamp_ms,
                evidence_path=str(out),
            )
        )
    job.frame_count += 1


def _process_image(db, detector, job, source: Path, settings_row, rules, model_classes) -> None:
    image = cv2.imread(str(source))
    if image is None:
        raise ValueError("Could not read the uploaded image.")
    _save_frame_outputs(db, detector, job, image, settings_row, rules, model_classes, 0, 0)


def _process_video(db, detector, job, source: Path, settings_row, rules, model_classes) -> None:
    cap = cv2.VideoCapture(str(source))
    if not cap.isOpened():
        raise ValueError("Could not open the uploaded video.")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    interval = max(1, int(round(fps / max(0.1, settings_row.video_sample_fps))))
    index = 0
    sampled = 0
    try:
        while sampled < settings_row.max_video_frames:
            ok, frame = cap.read()
            if not ok:
                break
            if index % interval == 0:
                timestamp_ms = int((index / fps) * 1000)
                _save_frame_outputs(
                    db, detector, job, frame, settings_row, rules, model_classes, sampled, timestamp_ms
                )
                sampled += 1
            index += 1
    finally:
        cap.release()
    if sampled == 0:
        raise ValueError("No frames could be sampled from the video.")
