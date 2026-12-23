from __future__ import annotations

import json
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import MODELS_DIR, RESULT_DIR, UPLOAD_DIR, settings
from app.models import AppSetting, SafetyRule
from app.services.rules import DEFAULT_RULES

ALLOWED_IMAGE = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
ALLOWED_VIDEO = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
ALLOWED_EXT = ALLOWED_IMAGE | ALLOWED_VIDEO
ALLOWED_MODEL_EXT = {".pt", ".onnx", ".engine"}


def validate_model_path(raw_path: str, organization_id: int | None = None) -> str:
    """
    Validates that model_path refers strictly to an approved, existing model file
    inside backend/models/ (shared root models) or backend/models/org_<organization_id>/.
    Prevents path traversal, arbitrary server filesystem access, symlink escapes,
    and cross-organization model access.
    """
    if not raw_path or not isinstance(raw_path, str):
        raise HTTPException(status_code=400, detail="Model path cannot be empty.")

    cleaned = raw_path.strip()
    if not cleaned or "\x00" in cleaned:
        raise HTTPException(status_code=400, detail="Invalid model path.")

    # Reject explicit parent-directory traversal components before resolving
    slash_norm = cleaned.replace("\\", "/")
    if any(part == ".." for part in slash_norm.split("/")):
        raise HTTPException(
            status_code=400,
            detail="Invalid model path: directory traversal is not permitted.",
        )

    models_base = MODELS_DIR.resolve()
    raw_p = Path(cleaned)

    # Support either an absolute path inside MODELS_DIR or a relative path inside MODELS_DIR
    if raw_p.is_absolute():
        candidate = raw_p.resolve()
    else:
        candidate = (models_base / raw_p).resolve()

    if candidate == models_base or not candidate.is_relative_to(models_base):
        raise HTTPException(
            status_code=400,
            detail="Model path must point to an approved model file inside backend/models/.",
        )

    if candidate.suffix.lower() not in ALLOWED_MODEL_EXT:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported model file extension. Allowed: {', '.join(sorted(ALLOWED_MODEL_EXT))}.",
        )

    rel = candidate.relative_to(models_base)
    if len(rel.parts) == 1:
        # Shared model file directly under backend/models/<file>
        pass
    elif len(rel.parts) == 2 and rel.parts[0].startswith("org_"):
        raw_org = rel.parts[0][4:]
        if not raw_org.isdigit():
            raise HTTPException(status_code=400, detail="Invalid organization model directory.")
        owner_org_id = int(raw_org)
        if organization_id is None or owner_org_id != int(organization_id):
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to access another organization's model file.",
            )
    else:
        raise HTTPException(
            status_code=400,
            detail="Model path must be in backend/models/ or your organization's model folder.",
        )

    if not candidate.is_file():
        raise HTTPException(
            status_code=400,
            detail="Specified model file does not exist in the approved models directory.",
        )

    return str(candidate)


def ensure_within_dir(base_dir: Path, target_path: Path) -> Path:
    """Resolves target_path and ensures it stays inside base_dir (prevents path traversal)."""
    base_resolved = base_dir.resolve()
    target_resolved = target_path.resolve()
    if not target_resolved.is_relative_to(base_resolved):
        raise HTTPException(status_code=400, detail="Invalid file path.")
    return target_resolved


def org_upload_dir(organization_id: int | None) -> Path:
    if organization_id is None:
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        return UPLOAD_DIR
    d = UPLOAD_DIR / f"org_{int(organization_id)}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def org_result_dir(organization_id: int | None) -> Path:
    if organization_id is None:
        RESULT_DIR.mkdir(parents=True, exist_ok=True)
        return RESULT_DIR
    d = RESULT_DIR / f"org_{int(organization_id)}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def media_url(relative_or_absolute: str | None, organization_id: int | None = None) -> str | None:
    if not relative_or_absolute:
        return None
    p = Path(relative_or_absolute)
    name = p.name
    if organization_id is not None:
        return f"{settings.public_media_prefix}/org_{int(organization_id)}/{name}"
    # Preserve org subdir if embedded in path
    if p.parent.name.startswith("org_"):
        return f"{settings.public_media_prefix}/{p.parent.name}/{name}"
    return f"{settings.public_media_prefix}/{name}"


def save_upload(
    file: UploadFile,
    max_mb: int,
    organization_id: int | None = None,
) -> tuple[Path, str, str]:
    original = Path(file.filename or "upload").name
    suffix = Path(original).suffix.lower()
    if suffix not in ALLOWED_EXT:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{suffix}'. Allowed: {', '.join(sorted(ALLOWED_EXT))}",
        )
    media_type = "image" if suffix in ALLOWED_IMAGE else "video"
    stored_name = f"{uuid.uuid4().hex}{suffix}"
    target_dir = org_upload_dir(organization_id)
    dest = ensure_within_dir(target_dir, target_dir / stored_name)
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


def result_path(job_id: str, frame_index: int, organization_id: int | None = None) -> Path:
    safe_job_id = Path(str(job_id)).name
    target_dir = org_result_dir(organization_id)
    return ensure_within_dir(target_dir, target_dir / f"{safe_job_id}_f{frame_index}.jpg")


def get_or_create_settings(db: Session, organization_id: int | None = None) -> AppSetting:
    if organization_id is not None:
        row = db.query(AppSetting).filter(AppSetting.organization_id == organization_id).first()
    else:
        row = db.query(AppSetting).filter(AppSetting.organization_id.is_(None)).first()
        if not row:
            row = db.query(AppSetting).first()
    if row:
        return row
    from app.config import settings as app_settings

    # Copy sensible defaults from an existing template if available
    template = db.query(AppSetting).first()
    row = AppSetting(
        organization_id=organization_id,
        model_path=template.model_path if template else app_settings.default_model_path,
        confidence_threshold=template.confidence_threshold if template else 0.35,
        iou_threshold=template.iou_threshold if template else 0.45,
        video_sample_fps=template.video_sample_fps if template else 1.0,
        max_video_frames=template.max_video_frames if template else 45,
        max_upload_mb=template.max_upload_mb if template else app_settings.max_upload_mb,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def seed_rules(db: Session, organization_id: int | None = None) -> None:
    if organization_id is not None:
        q = db.query(SafetyRule.rule_key).filter(SafetyRule.organization_id == organization_id)
    else:
        q = db.query(SafetyRule.rule_key).filter(SafetyRule.organization_id.is_(None))
    existing_keys = {rule_key for (rule_key,) in q.all()}

    for item in DEFAULT_RULES:
        if item["rule_key"] in existing_keys:
            continue

        db.add(
            SafetyRule(
                organization_id=organization_id,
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


def ensure_org_rules(db: Session, organization_id: int) -> list[SafetyRule]:
    """Ensures an organization has its own seeded SafetyRule rows and returns them."""
    rules = (
        db.query(SafetyRule)
        .filter(SafetyRule.organization_id == organization_id)
        .order_by(SafetyRule.id.asc())
        .all()
    )
    if not rules:
        seed_rules(db, organization_id=organization_id)
        rules = (
            db.query(SafetyRule)
            .filter(SafetyRule.organization_id == organization_id)
            .order_by(SafetyRule.id.asc())
            .all()
        )
    return rules
