from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.deps import OrgContext, require_permission
from app.models import DetectionJob, SafetyIncident, Violation
from app.permissions import PERM_REPORTS_READ
from app.services.audit import log_activity
from app.services.reports import build_csv, build_pdf

router = APIRouter(prefix="/api/reports", tags=["reports"])


def _rows(db: Session, org_id: int, status: str | None):
    q = (
        db.query(Violation)
        .options(selectinload(Violation.job))
        .join(DetectionJob, Violation.job_id == DetectionJob.id)
        .filter(
            Violation.organization_id == org_id,
            DetectionJob.organization_id == org_id,
        )
        .order_by(Violation.created_at.desc())
    )
    if status:
        q = q.filter(Violation.status == status)
    return q.all()


@router.get("/csv")
def report_csv(
    status: str | None = Query(default=None),
    ctx: OrgContext = Depends(require_permission(PERM_REPORTS_READ)),
    db: Session = Depends(get_db),
):
    rows = _rows(db, ctx.organization_id, status)
    payload = build_csv(rows)
    log_activity(
        db,
        action="report_generated",
        organization_id=ctx.organization_id,
        user_id=ctx.user.id,
        resource_type="report",
        resource_id="csv",
        description=f"Generated CSV compliance report ({len(rows)} violations, filter={status or 'all'}).",
        commit=True,
    )
    return Response(
        content=payload,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=safety-report.csv"},
    )


@router.get("/pdf")
def report_pdf(
    status: str | None = Query(default=None),
    ctx: OrgContext = Depends(require_permission(PERM_REPORTS_READ)),
    db: Session = Depends(get_db),
):
    incidents = (
        db.query(SafetyIncident)
        .filter(SafetyIncident.organization_id == ctx.organization_id)
        .order_by(SafetyIncident.created_at.desc())
        .all()
    )
    rows = _rows(db, ctx.organization_id, status)
    payload = build_pdf(rows, incidents)
    log_activity(
        db,
        action="report_generated",
        organization_id=ctx.organization_id,
        user_id=ctx.user.id,
        resource_type="report",
        resource_id="pdf",
        description=f"Generated PDF compliance report ({len(rows)} violations, {len(incidents)} incidents).",
        commit=True,
    )
    return Response(
        content=payload,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=safety-report.pdf"},
    )
