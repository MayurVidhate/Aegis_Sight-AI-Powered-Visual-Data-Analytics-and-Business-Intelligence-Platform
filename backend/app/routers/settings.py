from __future__ import annotations

import json

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import MODELS_DIR
from app.database import get_db
from app.deps import OrgContext, detector_from_app, require_permission
from app.models import SafetyRule
from app.permissions import PERM_RULES_READ, PERM_RULES_UPDATE, PERM_SETTINGS_READ, PERM_SETTINGS_UPDATE
from app.schemas import AppSettingsOut, AppSettingsUpdate, ModelStatus, SafetyRuleOut, SafetyRuleUpdate
from app.services.audit import log_activity
from app.services.detector import Detector, is_ppe_capable
from app.services.rules import parse_aliases
from app.services.storage import ensure_org_rules, get_or_create_settings, validate_model_path

router = APIRouter(prefix="/api", tags=["settings"])


def build_model_status(detector: Detector, model_path: str, rules: list[SafetyRule]) -> ModelStatus:
    info = detector.status(model_path)
    groups = [parse_aliases(rule.class_aliases) for rule in rules if rule.enabled]
    capable, matched, missing = is_ppe_capable(info.class_names, groups)
    message = info.message
    if info.ready and info.class_names and not capable:
        message += (
            " None of the enabled PPE rules match this model's classes. "
            "A COCO model typically has 'person' but not helmet/vest. Train or download a PPE model."
        )
    return ModelStatus(
        ready=info.ready,
        model_path=info.model_path,
        exists=info.exists,
        class_names=info.class_names,
        ppe_capable=capable,
        matched_rule_keys=matched,
        unavailable_rule_keys=missing,
        message=message,
    )


def rule_to_out(rule: SafetyRule, class_names: list[str] | None = None) -> SafetyRuleOut:
    aliases = parse_aliases(rule.class_aliases)
    available = None
    if class_names is not None:
        from app.services.rules import model_supports_aliases

        available = model_supports_aliases(class_names, aliases)
    return SafetyRuleOut(
        id=rule.id,
        name=rule.name,
        rule_key=rule.rule_key,
        description=rule.description,
        class_aliases=aliases,
        person_aliases=parse_aliases(rule.person_aliases),
        enabled=rule.enabled,
        severity=rule.severity,
        class_available=available,
    )


@router.get("/settings", response_model=AppSettingsOut)
def read_settings(
    ctx: OrgContext = Depends(require_permission(PERM_SETTINGS_READ)),
    db: Session = Depends(get_db),
    detector: Detector = Depends(detector_from_app),
):
    row = get_or_create_settings(db, organization_id=ctx.organization_id)
    rules = ensure_org_rules(db, ctx.organization_id)
    return AppSettingsOut(
        model_path=row.model_path,
        confidence_threshold=row.confidence_threshold,
        iou_threshold=row.iou_threshold,
        video_sample_fps=row.video_sample_fps,
        max_video_frames=row.max_video_frames,
        max_upload_mb=row.max_upload_mb,
        updated_at=row.updated_at,
        model=build_model_status(detector, row.model_path, rules),
    )


@router.put("/settings", response_model=AppSettingsOut)
def update_settings(
    payload: AppSettingsUpdate,
    ctx: OrgContext = Depends(require_permission(PERM_SETTINGS_UPDATE)),
    db: Session = Depends(get_db),
    detector: Detector = Depends(detector_from_app),
):
    row = get_or_create_settings(db, organization_id=ctx.organization_id)
    data = payload.model_dump(exclude_unset=True)
    if "model_path" in data:
        if data["model_path"] is None:
            data.pop("model_path")
        else:
            data["model_path"] = validate_model_path(data["model_path"], ctx.organization_id)
    for key, value in data.items():
        setattr(row, key, value)
    log_details = ", ".join(data.keys())
    if "model_path" in data:
        try:
            rel_model = Path(data["model_path"]).resolve().relative_to(MODELS_DIR.resolve()).as_posix()
        except Exception:
            rel_model = Path(data["model_path"]).name
        log_details = f"{log_details} (model={rel_model})"
    log_activity(
        db,
        action="settings_updated",
        organization_id=ctx.organization_id,
        user_id=ctx.user.id,
        resource_type="settings",
        resource_id=row.id,
        description=f"Updated detection settings: {log_details}.",
    )
    db.commit()
    db.refresh(row)
    rules = ensure_org_rules(db, ctx.organization_id)
    return AppSettingsOut(
        model_path=row.model_path,
        confidence_threshold=row.confidence_threshold,
        iou_threshold=row.iou_threshold,
        video_sample_fps=row.video_sample_fps,
        max_video_frames=row.max_video_frames,
        max_upload_mb=row.max_upload_mb,
        updated_at=row.updated_at,
        model=build_model_status(detector, row.model_path, rules),
    )


@router.get("/rules", response_model=list[SafetyRuleOut])
def list_rules(
    ctx: OrgContext = Depends(require_permission(PERM_RULES_READ)),
    db: Session = Depends(get_db),
    detector: Detector = Depends(detector_from_app),
):
    row = get_or_create_settings(db, organization_id=ctx.organization_id)
    info = detector.status(row.model_path)
    rules = ensure_org_rules(db, ctx.organization_id)
    return [rule_to_out(rule, info.class_names) for rule in rules]


@router.patch("/rules/{rule_id}", response_model=SafetyRuleOut)
def patch_rule(
    rule_id: int,
    payload: SafetyRuleUpdate,
    ctx: OrgContext = Depends(require_permission(PERM_RULES_UPDATE)),
    db: Session = Depends(get_db),
    detector: Detector = Depends(detector_from_app),
):
    rule = (
        db.query(SafetyRule)
        .filter(SafetyRule.id == rule_id, SafetyRule.organization_id == ctx.organization_id)
        .first()
    )
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found.")
    data = payload.model_dump(exclude_unset=True)
    if "class_aliases" in data and data["class_aliases"] is not None:
        rule.class_aliases = json.dumps(data.pop("class_aliases"))
    if "person_aliases" in data and data["person_aliases"] is not None:
        rule.person_aliases = json.dumps(data.pop("person_aliases"))
    for key, value in data.items():
        setattr(rule, key, value)
    log_activity(
        db,
        action="safety_rule_updated",
        organization_id=ctx.organization_id,
        user_id=ctx.user.id,
        resource_type="safety_rule",
        resource_id=rule.id,
        description=f"Updated safety rule '{rule.name}'.",
    )
    db.commit()
    db.refresh(rule)
    settings_row = get_or_create_settings(db, organization_id=ctx.organization_id)
    info = detector.status(settings_row.model_path)
    return rule_to_out(rule, info.class_names)
