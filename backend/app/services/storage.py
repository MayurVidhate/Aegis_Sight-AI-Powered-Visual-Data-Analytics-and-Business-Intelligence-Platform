from __future__ import annotations

import json
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import RESULT_DIR, UPLOAD_DIR, settings
from app.models import AppSetting, SafetyRule
from app.services.rules import DEFAULT_RULES

ALLOWED_IMAGE = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
ALLOWED_VIDEO = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
ALLOWED_EXT = ALLOWED_IMAGE | ALLOWED_VIDEO


def media_url(relative_or_absolute: str | None) -> str | None:
    if not relative_or_absolute:
        return None
    name = Path(relative_or_absolute).name
    return f"{settings.public_media_prefix}/{name}"


def save_upload(file: UploadFile, max_mb: int) -> tuple[Path, str, str]:
    original = Path(file.filename or "upload").name
    suffix = Path(original).suffix.lower()
    if suffix not in ALLOWED_EXT:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{suffix}'. Allowed: {', '.join(sorted(ALLOWED_EXT))}",
        )
    media_type = "image" if suffix in ALLOWED_IMAGE else "video"
    stored_name = f"{uuid.uuid4().hex}{suffix}"
    dest = UPLOAD_DIR / stored_name
    size = 0
    limit = max_mb * 1024 * 1024
    with dest.open("wb") as buffer:
        while True:
            chunk = file.file.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            if size > limit:
                buffer.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(status_code=400, detail=f"File exceeds the {max_mb} MB upload limit.")
            buffer.write(chunk)
    if size == 0:
        dest.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Empty file.")
    return dest, original, media_type


def result_path(job_id: str, frame_index: int) -> Path:
    return RESULT_DIR / f"{job_id}_f{frame_index}.jpg"


def get_or_create_settings(db: Session) -> AppSetting:
    row = db.query(AppSetting).first()
    if row:
        return row
    from app.config import settings as app_settings

    row = AppSetting(
        model_path=app_settings.default_model_path,
        confidence_threshold=0.35,
        iou_threshold=0.45,
        video_sample_fps=1.0,
        max_video_frames=45,
        max_upload_mb=app_settings.max_upload_mb,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row



def seed_rules(db: Session) -> None:
    existing_keys = {
        rule_key
        for (rule_key,) in db.query(SafetyRule.rule_key).all()
    }

    for item in DEFAULT_RULES:
        if item["rule_key"] in existing_keys:
            continue

        db.add(
            SafetyRule(
                name=item["name"],
                rule_key=item["rule_key"],
                description=item["description"],
                class_aliases=json.dumps(item["class_aliases"]),
                person_aliases=json.dumps(item["person_aliases"]),
                enabled=item["enabled"],
                severity=item["severity"],
            )
        )

    db.commit()



def seed_demo_user(db: Session) -> None:
    from app.models import User
    from app.security import hash_password

    if db.query(User).first() is None:
        demo_user = User(
            email="safety.officer@aegis.com",
            full_name="Chief Safety Officer",
            password_hash=hash_password("SafetyPass123"),
        )
        db.add(demo_user)
        db.commit()
