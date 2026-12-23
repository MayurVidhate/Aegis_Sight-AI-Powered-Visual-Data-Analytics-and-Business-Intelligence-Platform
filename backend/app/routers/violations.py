from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.deps import OrgContext, require_permission
from app.models import Violation
from app.permissions import PERM_VIOLATIONS_READ, PERM_VIOLATIONS_REVIEW
from app.routers.jobs import to_violation
from app.schemas import ViolationOut, ViolationReviewIn
from app.services.audit import log_activity

router = APIRouter(prefix="/api/violations", tags=["violations"])

REVIEWABLE = {"potential_violation", "needs_review"}
REVIEW_TARGETS = {"confirmed_violation", "cleared", "needs_review"}


@router.get("", response_model=list[ViolationOut])
def list_violations(
    status: str | None = Query(default=None),
    ctx: OrgContext = Depends(require_permission(PERM_VIOLATIONS_READ)),
    db: Session = Depends(get_db),
):
    q = (
        db.query(Violation)
        .options(selectinload(Violation.job))
        .filter(Violation.organization_id == ctx.organization_id)
        .order_by(Violation.created_at.desc())
    )
    if status:
        q = q.filter(Violation.status == status)
    return [to_violation(row) for row in q.all()]


@router.patch("/{violation_id}", response_model=ViolationOut)
def review_violation(
    violation_id: int,
    payload: ViolationReviewIn,
    ctx: OrgContext = Depends(require_permission(PERM_VIOLATIONS_REVIEW)),
    db: Session = Depends(get_db),
):
    row = (
        db.query(Violation)
        .filter(
            Violation.id == violation_id,
            Violation.organization_id == ctx.organization_id,
        )
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Violation not found.")
    if payload.status not in REVIEW_TARGETS:
        raise HTTPException(
            status_code=400,
            detail="Status must be confirmed_violation, cleared, or needs_review.",
        )
    if row.status not in REVIEWABLE and payload.status != row.status:
        raise HTTPException(
            status_code=400,
            detail="A reviewed violation cannot be changed to a different status.",
        )
    old_status = row.status
    row.status = payload.status
    if payload.notes is not None:
        row.notes = payload.notes
    row.reviewed_at = datetime.now(timezone.utc)
    row.reviewed_by = ctx.user.id
    log_activity(
        db,
        action="violation_reviewed",
        organization_id=ctx.organization_id,
        user_id=ctx.user.id,
        resource_type="violation",
        resource_id=row.id,
        description=f"Reviewed violation #{row.id} ({row.rule_name}): {old_status} -> {payload.status}.",
    )
    db.commit()
    db.refresh(row)
    db.refresh(row, attribute_names=["job"])
    return to_violation(row)
