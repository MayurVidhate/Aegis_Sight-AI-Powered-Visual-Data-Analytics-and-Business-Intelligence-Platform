from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_platform_admin
from app.models import (
    ActivityLog,
    DetectionJob,
    Organization,
    OrganizationInvitation,
    OrganizationMember,
    SafetyDocument,
    SafetyIncident,
    User,
    Violation,
)
from app.permissions import ROLE_ORG_ADMIN
from app.routers.auth import _as_utc, slugify_org_name
from app.schemas import (
    ActivityLogOut,
    PlatformOrgCreateIn,
    PlatformOrgStatusUpdateIn,
    PlatformOrganizationOut,
    PlatformStatsOut,
    PlatformUserOut,
)
from app.security import hash_token, new_invitation_token
from app.services.audit import log_activity
from app.services.storage import get_or_create_settings, seed_rules

router = APIRouter(
    prefix="/api/platform",
    tags=["platform-admin"],
    dependencies=[Depends(require_platform_admin)],
)


def _org_to_platform_out(db: Session, org: Organization) -> PlatformOrganizationOut:
    member_count = (
        db.query(func.count(OrganizationMember.id))
        .filter(OrganizationMember.organization_id == org.id)
        .scalar()
        or 0
    )
    job_count = (
        db.query(func.count(DetectionJob.id)).filter(DetectionJob.organization_id == org.id).scalar() or 0
    )
    incident_count = (
        db.query(func.count(SafetyIncident.id)).filter(SafetyIncident.organization_id == org.id).scalar() or 0
    )
    doc_count = (
        db.query(func.count(SafetyDocument.id)).filter(SafetyDocument.organization_id == org.id).scalar() or 0
    )
    violation_count = (
        db.query(func.count(Violation.id)).filter(Violation.organization_id == org.id).scalar() or 0
    )
    return PlatformOrganizationOut(
        id=org.id,
        name=org.name,
        slug=org.slug,
        industry=org.industry or "",
        contact_email=org.contact_email or "",
        status=org.status,
        member_count=int(member_count),
        job_count=int(job_count),
        incident_count=int(incident_count),
        document_count=int(doc_count),
        violation_count=int(violation_count),
        created_at=_as_utc(org.created_at) or datetime.now(timezone.utc),
        updated_at=_as_utc(org.updated_at) or datetime.now(timezone.utc),
    )


@router.get("/statistics", response_model=PlatformStatsOut)
def get_platform_statistics(db: Session = Depends(get_db)):
    total_orgs = db.query(func.count(Organization.id)).scalar() or 0
    active_orgs = (
        db.query(func.count(Organization.id)).filter(Organization.status == "active").scalar() or 0
    )
    suspended_orgs = (
        db.query(func.count(Organization.id)).filter(Organization.status == "suspended").scalar() or 0
    )
    total_users = db.query(func.count(User.id)).scalar() or 0
    active_users = db.query(func.count(User.id)).filter(User.is_active.is_(True)).scalar() or 0
    total_jobs = db.query(func.count(DetectionJob.id)).scalar() or 0
    total_incidents = db.query(func.count(SafetyIncident.id)).scalar() or 0
    total_docs = db.query(func.count(SafetyDocument.id)).scalar() or 0
    total_violations = db.query(func.count(Violation.id)).scalar() or 0

    return PlatformStatsOut(
        total_organizations=int(total_orgs),
        active_organizations=int(active_orgs),
        suspended_organizations=int(suspended_orgs),
        total_users=int(total_users),
        active_users=int(active_users),
        total_jobs=int(total_jobs),
        total_incidents=int(total_incidents),
        total_documents=int(total_docs),
        total_violations=int(total_violations),
    )


@router.get("/organizations", response_model=list[PlatformOrganizationOut])
def list_platform_organizations(
    search: str | None = Query(default=None),
    org_status: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
):
    q = db.query(Organization)
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(
            or_(
                Organization.name.ilike(term),
                Organization.slug.ilike(term),
                Organization.industry.ilike(term),
                Organization.contact_email.ilike(term),
            )
        )
    if org_status:
        q = q.filter(Organization.status == org_status)
    orgs = q.order_by(Organization.created_at.desc()).all()
    return [_org_to_platform_out(db, o) for o in orgs]


@router.get("/organizations/{organization_id}", response_model=PlatformOrganizationOut)
def get_platform_organization(organization_id: int, db: Session = Depends(get_db)):
    org = db.get(Organization, organization_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found.")
    return _org_to_platform_out(db, org)


@router.post("/organizations", response_model=PlatformOrganizationOut, status_code=status.HTTP_201_CREATED)
def create_platform_organization(
    payload: PlatformOrgCreateIn,
    admin_user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    name = payload.name.strip()
    slug = slugify_org_name(name)
    if db.query(Organization).filter(Organization.slug == slug).first() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Organization with slug '{slug}' already exists.",
        )
    now = datetime.now(timezone.utc)
    org = Organization(
        name=name,
        slug=slug,
        industry=payload.industry.strip(),
        description=payload.description.strip(),
        contact_email=payload.contact_email.lower().strip(),
        status="active",
        preferences_json=json.dumps({"supervisor_email": payload.contact_email.lower().strip()}),
        created_at=now,
        updated_at=now,
    )
    db.add(org)
    db.flush()

    if payload.admin_email:
        from datetime import timedelta

        raw = new_invitation_token()
        db.add(
            OrganizationInvitation(
                organization_id=org.id,
                email=payload.admin_email.lower().strip(),
                role=ROLE_ORG_ADMIN,
                token_hash=hash_token(raw),
                expires_at=now + timedelta(hours=72),
                invited_by=admin_user.id,
                created_at=now,
            )
        )

    log_activity(
        db,
        action="platform_organization_created",
        organization_id=org.id,
        user_id=admin_user.id,
        resource_type="organization",
        resource_id=org.id,
        description=f"Platform admin {admin_user.email} created organization '{org.name}'.",
    )
    db.commit()
    db.refresh(org)
    get_or_create_settings(db, organization_id=org.id)
    seed_rules(db, organization_id=org.id)
    return _org_to_platform_out(db, org)


@router.patch("/organizations/{organization_id}/status", response_model=PlatformOrganizationOut)
def update_organization_status(
    organization_id: int,
    payload: PlatformOrgStatusUpdateIn,
    admin_user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    if payload.status not in {"active", "suspended"}:
        raise HTTPException(status_code=400, detail="Status must be 'active' or 'suspended'.")

    org = db.get(Organization, organization_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found.")

    old_status = org.status
    org.status = payload.status
    org.updated_at = datetime.now(timezone.utc)

    log_activity(
        db,
        action="platform_organization_status_changed",
        organization_id=org.id,
        user_id=admin_user.id,
        resource_type="organization",
        resource_id=org.id,
        description=f"Platform admin {admin_user.email} changed '{org.name}' status from {old_status} to {payload.status}.",
    )
    db.commit()
    db.refresh(org)
    return _org_to_platform_out(db, org)


@router.get("/users", response_model=list[PlatformUserOut])
def list_platform_users(
    search: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    q = db.query(User)
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(or_(User.full_name.ilike(term), User.email.ilike(term)))
    users = q.order_by(User.created_at.desc()).limit(200).all()
    out: list[PlatformUserOut] = []
    for u in users:
        cnt = (
            db.query(func.count(OrganizationMember.id))
            .filter(OrganizationMember.user_id == u.id)
            .scalar()
            or 0
        )
        out.append(
            PlatformUserOut(
                id=u.id,
                full_name=u.full_name or "",
                email=u.email,
                is_active=bool(u.is_active),
                is_platform_admin=bool(u.is_platform_admin),
                organization_count=int(cnt),
                last_login=_as_utc(u.last_login),
                created_at=_as_utc(u.created_at) or datetime.now(timezone.utc),
            )
        )
    return out


@router.get("/activity-logs", response_model=list[ActivityLogOut])
def list_platform_activity_logs(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(ActivityLog, User, Organization)
        .outerjoin(User, ActivityLog.user_id == User.id)
        .outerjoin(Organization, ActivityLog.organization_id == Organization.id)
        .order_by(ActivityLog.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [
        ActivityLogOut(
            id=a.id,
            organization_id=a.organization_id,
            organization_name=org.name if org else None,
            user_id=a.user_id,
            user_email=u.email if u else None,
            user_name=u.full_name if u else None,
            action=a.action,
            resource_type=a.resource_type,
            resource_id=a.resource_id,
            description=a.description,
            created_at=_as_utc(a.created_at) or datetime.now(timezone.utc),
        )
        for a, u, org in rows
    ]
