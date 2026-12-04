from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import DetectionJob, SafetyIncident, Violation
from app.services.reports import build_csv, build_pdf

router = APIRouter(prefix="/api/reports", tags=["reports"])


def _rows(db: Session, status: str | None):
    q = (
        db.query(Violation)
        .options(selectinload(Violation.job))
        .join(DetectionJob, Violation.job_id == DetectionJob.id)
        .order_by(Violation.created_at.desc())
    )
    if status:
        q = q.filter(Violation.status == status)
    return q.all()


@router.get("/csv")
def report_csv(status: str | None = Query(default=None), db: Session = Depends(get_db)):
    payload = build_csv(_rows(db, status))
    return Response(
        content=payload,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=safety-report.csv"},
    )


@router.get("/pdf")
def report_pdf(status: str | None = Query(default=None), db: Session = Depends(get_db)):
    incidents = (
        db.query(SafetyIncident)
        .order_by(SafetyIncident.created_at.desc())
        .all()
    )
    payload = build_pdf(_rows(db, status), incidents)
    return Response(
        content=payload,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=safety-report.pdf"},
    )
