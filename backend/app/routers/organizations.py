from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, text
from sqlalchemy.orm import Session

from app.config import LOGOS_DIR, settings
from app.database import get_db
from app.deps import (
    OrgContext,
    get_current_user,
    get_current_user_media,
    get_optional_user,
    get_org_context,
    require_permission,
)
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
from app.permissions import (
    PERM_ACTIVITY_READ,
    PERM_MEMBERS_INVITE,
    PERM_MEMBERS_MANAGE,
    PERM_MEMBERS_READ,
    PERM_ORG_UPDATE,
    ROLE_LABELS,
    ROLE_ORG_ADMIN,
    is_valid_org_role,
)
from app.routers.auth import (
    _as_utc,
    build_memberships_out,
    build_user_out,
    org_logo_url,
    set_session_cookie,
    slugify_org_name,
)
from app.schemas import (
    ActivityLogOut,
    InvitationAcceptIn,
    InvitationCreateIn,
    InvitationOut,
    InvitationPreviewOut,
    MembershipOut,
    OrgAdminOverviewOut,
    OrganizationDetailOut,
    OrganizationMemberDetailOut,
    OrganizationMemberUpdateIn,
    OrganizationRegisterIn,
    OrganizationSwitchIn,
    OrganizationUpdateIn,
    TokenOut,
)
from app.security import (
    create_access_token,
    hash_password,
    hash_token,
    new_invitation_token,
    verify_password,
)
from app.services.audit import log_activity
from app.services.rate_limit import rate_limit_auth
from app.services.storage import ensure_within_dir, get_or_create_settings, seed_rules

logger = logging.getLogger("aegis_sight.organizations")
router = APIRouter(prefix="/api/organizations", tags=["organizations"])

ALLOWED_LOGO_EXT = {".png", ".jpg", ".jpeg", ".webp"}


def _parse_prefs(raw: str | None) -> dict:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _org_detail_out(db: Session, org: Organization) -> OrganizationDetailOut:
    total_members = (
        db.query(func.count(OrganizationMember.id))
        .filter(OrganizationMember.organization_id == org.id)
        .scalar()
        or 0
    )
    active_members = (
        db.query(func.count(OrganizationMember.id))
        .join(User, OrganizationMember.user_id == User.id)
        .filter(
            OrganizationMember.organization_id == org.id,
            OrganizationMember.membership_status == "active",
            User.is_active.is_(True),
        )
        .scalar()
        or 0
    )
    return OrganizationDetailOut(
        id=org.id,
        name=org.name,
        slug=org.slug,
        description=org.description or "",
        industry=org.industry or "",
        contact_email=org.contact_email or "",
        contact_phone=org.contact_phone or "",
        address=org.address or "",
        logo_url=org_logo_url(org),
        status=org.status,
        preferences=_parse_prefs(org.preferences_json),
        created_at=_as_utc(org.created_at) or datetime.now(timezone.utc),
        updated_at=_as_utc(org.updated_at) or datetime.now(timezone.utc),
        member_count=int(total_members),
        active_member_count=int(active_members),
    )


def _member_detail_out(m: OrganizationMember, u: User) -> OrganizationMemberDetailOut:
    return OrganizationMemberDetailOut(
        id=m.id,
        organization_id=m.organization_id,
        user_id=u.id,
        full_name=u.full_name or "",
        email=u.email,
        role=m.role,
        role_label=ROLE_LABELS.get(m.role, m.role),
        membership_status=m.membership_status,
        user_is_active=bool(u.is_active),
        last_login=_as_utc(u.last_login),
        invited_at=_as_utc(m.invited_at),
        joined_at=_as_utc(m.joined_at) or datetime.now(timezone.utc),
    )


def _activity_to_out(entry: ActivityLog, user: User | None, org: Organization | None) -> ActivityLogOut:
    return ActivityLogOut(
        id=entry.id,
        organization_id=entry.organization_id,
        organization_name=org.name if org else None,
        user_id=entry.user_id,
        user_email=user.email if user else None,
        user_name=user.full_name if user else None,
        action=entry.action,
        resource_type=entry.resource_type,
        resource_id=entry.resource_id,
        description=entry.description,
        created_at=_as_utc(entry.created_at) or datetime.now(timezone.utc),
    )


def _invitation_status(inv: OrganizationInvitation) -> str:
    now = datetime.now(timezone.utc)
    if inv.accepted_at is not None:
        return "accepted"
    if inv.revoked_at is not None:
        return "revoked"
    exp = _as_utc(inv.expires_at)
    if exp and exp < now:
        return "expired"
    return "pending"


def _send_invitation_email(to_email: str, org_name: str, role_label: str, invite_url: str) -> None:
    if not (settings.smtp_host and settings.smtp_user and settings.smtp_from):
        logger.info("[DEV INVITATION] %s invited to %s (%s) -> %s", to_email, org_name, role_label, invite_url)
        return
    try:
        import smtplib
        from email.mime.text import MIMEText

        body = (
            f"You have been invited to join {org_name} on Aegis Sight as a {role_label}.\n\n"
            f"Accept your invitation using the link below:\n{invite_url}\n\n"
            f"This invitation expires in {settings.invitation_expire_hours} hours.\n"
        )
        msg = MIMEText(body)
        msg["Subject"] = f"Invitation to join {org_name} on Aegis Sight"
        msg["From"] = settings.smtp_from
        msg["To"] = to_email
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as s:
            if settings.smtp_use_tls:
                s.starttls()
            if settings.smtp_password:
                s.login(settings.smtp_user, settings.smtp_password)
            s.sendmail(settings.smtp_from, [to_email], msg.as_string())
    except Exception as exc:
        logger.warning("Failed to send invitation email to %s: %s", to_email, exc)


# ==============================================================================
# PUBLIC ORGANIZATION REGISTRATION & ONBOARDING
# ==============================================================================


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register_organization(
    payload: OrganizationRegisterIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    rate_limit_auth("org_register", request, limit=15, window_seconds=60)

    if payload.password != payload.confirm_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password and confirmation password do not match.",
        )

    company_name = payload.company_name.strip()
    admin_email = payload.admin_email.lower().strip()
    org_email = payload.organization_email.lower().strip()
    slug = slugify_org_name(company_name)

    if db.bind is not None and db.bind.dialect.name == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))

    if db.query(Organization).filter(Organization.slug == slug).first() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"An organization with identifier '{slug}' already exists. Please choose a distinct company name.",
        )

    if db.query(User).filter(User.email == admin_email).first() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this administrator email already exists. Please sign in or use a different email.",
        )

    now = datetime.now(timezone.utc)
    try:
        org = Organization(
            name=company_name,
            slug=slug,
            description=payload.description.strip(),
            industry=payload.industry.strip(),
            contact_email=org_email,
            status="active",
            preferences_json=json.dumps({"supervisor_email": org_email}),
            created_at=now,
            updated_at=now,
        )
        db.add(org)
        db.flush()

        # Never grant platform admin via public registration
        user = User(
            email=admin_email,
            full_name=payload.admin_full_name.strip(),
            password_hash=hash_password(payload.password),
            is_active=True,
            is_platform_admin=False,
            last_login=now,
            created_at=now,
            updated_at=now,
        )
        db.add(user)
        db.flush()

        membership = OrganizationMember(
            organization_id=org.id,
            user_id=user.id,
            role=ROLE_ORG_ADMIN,
            membership_status="active",
            joined_at=now,
        )
        db.add(membership)
        db.flush()

        log_activity(
            db,
            action="organization_created",
            organization_id=org.id,
            user_id=user.id,
            resource_type="organization",
            resource_id=org.id,
            description=f"Registered organization '{org.name}' ({org.slug}) with admin {user.email}.",
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(org)
    db.refresh(user)

    # Seed per-organization detection settings and PPE safety rules
    get_or_create_settings(db, organization_id=org.id)
    seed_rules(db, organization_id=org.id)

    token = create_access_token(user.id, user.email, organization_id=org.id, role=ROLE_ORG_ADMIN)
    set_session_cookie(response, token)
    user_out = build_user_out(user, db=db, active_org=org, active_role=ROLE_ORG_ADMIN)

    return TokenOut(
        access_token=token,
        token_type="bearer",
        user=user_out,
        active_organization=user_out.active_organization,
        active_role=ROLE_ORG_ADMIN,
        permissions=user_out.permissions,
        memberships=user_out.memberships,
        requires_org_selection=False,
    )


# ==============================================================================
# ACTIVE ORGANIZATION PROFILE & SWITCHING
# ==============================================================================


@router.get("/me", response_model=OrganizationDetailOut)
def get_my_organization(ctx: OrgContext = Depends(get_org_context), db: Session = Depends(get_db)):
    return _org_detail_out(db, ctx.organization)


@router.patch("/me", response_model=OrganizationDetailOut)
def update_my_organization(
    payload: OrganizationUpdateIn,
    ctx: OrgContext = Depends(require_permission(PERM_ORG_UPDATE)),
    db: Session = Depends(get_db),
):
    org = ctx.organization
    changes: list[str] = []

    if payload.name is not None:
        org.name = payload.name.strip()
        changes.append("name")
    if payload.description is not None:
        org.description = payload.description.strip()
        changes.append("description")
    if payload.industry is not None:
        org.industry = payload.industry.strip()
        changes.append("industry")
    if payload.contact_email is not None:
        org.contact_email = payload.contact_email.strip().lower()
        changes.append("contact_email")
    if payload.contact_phone is not None:
        org.contact_phone = payload.contact_phone.strip()
        changes.append("contact_phone")
    if payload.address is not None:
        org.address = payload.address.strip()
        changes.append("address")
    if payload.preferences is not None:
        current = _parse_prefs(org.preferences_json)
        # Only allow safe scalar preferences
        allowed_keys = {"supervisor_email", "default_zone", "timezone", "report_footer"}
        for k, v in payload.preferences.items():
            if k in allowed_keys and (v is None or isinstance(v, (str, int, float, bool))):
                current[k] = v
        org.preferences_json = json.dumps(current)
        changes.append("preferences")

    org.updated_at = datetime.now(timezone.utc)
    log_activity(
        db,
        action="organization_updated",
        organization_id=org.id,
        user_id=ctx.user.id,
        resource_type="organization",
        resource_id=org.id,
        description=f"Updated organization settings: {', '.join(changes) or 'no fields'}.",
    )
    db.commit()
    db.refresh(org)
    return _org_detail_out(db, org)


@router.post("/me/logo", response_model=OrganizationDetailOut)
def upload_organization_logo(
    file: UploadFile = File(...),
    ctx: OrgContext = Depends(require_permission(PERM_ORG_UPDATE)),
    db: Session = Depends(get_db),
):
    original = Path(file.filename or "logo.png").name
    ext = Path(original).suffix.lower()
    if ext not in ALLOWED_LOGO_EXT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported logo format. Allowed: PNG, JPG, JPEG, WebP.",
        )

    org_dir = LOGOS_DIR / f"org_{ctx.organization_id}"
    org_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"logo_{uuid.uuid4().hex[:12]}{ext}"
    dest = ensure_within_dir(org_dir, org_dir / safe_name)

    max_bytes = getattr(settings, "max_logo_mb", 2) * 1024 * 1024
    data = file.file.read(max_bytes + 1)
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded logo file is empty.")
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=400,
            detail=f"Logo exceeds the {getattr(settings, 'max_logo_mb', 2)} MB limit.",
        )

    dest.write_bytes(data)

    # Remove old logo file safely
    if ctx.organization.logo:
        old_path = org_dir / Path(ctx.organization.logo).name
        if old_path.exists():
            old_path.unlink(missing_ok=True)

    ctx.organization.logo = safe_name
    ctx.organization.updated_at = datetime.now(timezone.utc)
    log_activity(
        db,
        action="organization_logo_updated",
        organization_id=ctx.organization_id,
        user_id=ctx.user.id,
        resource_type="organization",
        resource_id=ctx.organization_id,
        description="Updated organization logo.",
    )
    db.commit()
    db.refresh(ctx.organization)
    return _org_detail_out(db, ctx.organization)


@router.get("/me/logo")
def get_organization_logo(
    org_id: int | None = Query(default=None),
    current_user: User = Depends(get_current_user_media),
    db: Session = Depends(get_db),
):
    target_org_id = org_id
    if target_org_id is None:
        m = (
            db.query(OrganizationMember)
            .filter(
                OrganizationMember.user_id == current_user.id,
                OrganizationMember.membership_status == "active",
            )
            .first()
        )
        if not m:
            raise HTTPException(status_code=404, detail="Logo not found.")
        target_org_id = m.organization_id
    else:
        if not current_user.is_platform_admin:
            m = (
                db.query(OrganizationMember)
                .filter(
                    OrganizationMember.organization_id == target_org_id,
                    OrganizationMember.user_id == current_user.id,
                    OrganizationMember.membership_status == "active",
                )
                .first()
            )
            if not m:
                raise HTTPException(status_code=403, detail="Not authorized to access this logo.")

    org = db.get(Organization, target_org_id)
    if not org or not org.logo:
        raise HTTPException(status_code=404, detail="Logo not found.")

    org_dir = LOGOS_DIR / f"org_{org.id}"
    path = ensure_within_dir(org_dir, org_dir / Path(org.logo).name)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Logo file not found.")
    return FileResponse(str(path))


@router.get("/my-memberships", response_model=list[MembershipOut])
def my_memberships(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return build_memberships_out(db, current_user.id)


@router.post("/switch", response_model=TokenOut)
def switch_organization(
    payload: OrganizationSwitchIn,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = (
        db.query(OrganizationMember)
        .filter(
            OrganizationMember.organization_id == payload.organization_id,
            OrganizationMember.user_id == current_user.id,
            OrganizationMember.membership_status == "active",
        )
        .first()
    )
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have active membership in the requested organization.",
        )

    org = db.get(Organization, payload.organization_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found.")
    if org.status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This organization is currently suspended.",
        )

    log_activity(
        db,
        action="organization_switched",
        organization_id=org.id,
        user_id=current_user.id,
        resource_type="organization",
        resource_id=org.id,
        description=f"Switched active organization context to '{org.name}'.",
        commit=True,
    )

    token = create_access_token(
        current_user.id,
        current_user.email,
        organization_id=org.id,
        role=membership.role,
    )
    set_session_cookie(response, token)
    user_out = build_user_out(current_user, db=db, active_org=org, active_role=membership.role)
    return TokenOut(
        access_token=token,
        token_type="bearer",
        user=user_out,
        active_organization=user_out.active_organization,
        active_role=membership.role,
        permissions=user_out.permissions,
        memberships=user_out.memberships,
        requires_org_selection=False,
    )


# ==============================================================================
# ORGANIZATION ADMIN OVERVIEW
# ==============================================================================


@router.get("/overview", response_model=OrgAdminOverviewOut)
def get_org_admin_overview(
    ctx: OrgContext = Depends(require_permission(PERM_MEMBERS_READ)),
    db: Session = Depends(get_db),
):
    org_id = ctx.organization_id
    total_users = (
        db.query(func.count(OrganizationMember.id))
        .filter(OrganizationMember.organization_id == org_id)
        .scalar()
        or 0
    )
    active_users = (
        db.query(func.count(OrganizationMember.id))
        .join(User, OrganizationMember.user_id == User.id)
        .filter(
            OrganizationMember.organization_id == org_id,
            OrganizationMember.membership_status == "active",
            User.is_active.is_(True),
        )
        .scalar()
        or 0
    )
    now = datetime.now(timezone.utc)
    pending_invs = (
        db.query(func.count(OrganizationInvitation.id))
        .filter(
            OrganizationInvitation.organization_id == org_id,
            OrganizationInvitation.accepted_at.is_(None),
            OrganizationInvitation.revoked_at.is_(None),
            OrganizationInvitation.expires_at > now,
        )
        .scalar()
        or 0
    )
    total_jobs = (
        db.query(func.count(DetectionJob.id)).filter(DetectionJob.organization_id == org_id).scalar() or 0
    )
    total_docs = (
        db.query(func.count(SafetyDocument.id)).filter(SafetyDocument.organization_id == org_id).scalar() or 0
    )
    total_incidents = (
        db.query(func.count(SafetyIncident.id)).filter(SafetyIncident.organization_id == org_id).scalar() or 0
    )
    confirmed_violations = (
        db.query(func.count(Violation.id))
        .filter(Violation.organization_id == org_id, Violation.status == "confirmed_violation")
        .scalar()
        or 0
    )
    pending_reviews = (
        db.query(func.count(Violation.id))
        .filter(
            Violation.organization_id == org_id,
            Violation.status.in_(["potential_violation", "needs_review"]),
        )
        .scalar()
        or 0
    )
    recent_rows = (
        db.query(ActivityLog, User)
        .outerjoin(User, ActivityLog.user_id == User.id)
        .filter(ActivityLog.organization_id == org_id)
        .order_by(ActivityLog.created_at.desc())
        .limit(12)
        .all()
    )
    return OrgAdminOverviewOut(
        organization=_org_detail_out(db, ctx.organization),
        total_users=int(total_users),
        active_users=int(active_users),
        pending_invitations=int(pending_invs),
        total_jobs=int(total_jobs),
        total_documents=int(total_docs),
        total_incidents=int(total_incidents),
        confirmed_violations=int(confirmed_violations),
        pending_reviews=int(pending_reviews),
        recent_activities=[_activity_to_out(a, u, ctx.organization) for a, u in recent_rows],
    )


# ==============================================================================
# MEMBERSHIP MANAGEMENT (ORG ADMIN ONLY)
# ==============================================================================


@router.get("/members", response_model=list[OrganizationMemberDetailOut])
def list_members(
    search: str | None = Query(default=None),
    role: str | None = Query(default=None),
    membership_status: str | None = Query(default=None, alias="status"),
    ctx: OrgContext = Depends(require_permission(PERM_MEMBERS_READ)),
    db: Session = Depends(get_db),
):
    q = (
        db.query(OrganizationMember, User)
        .join(User, OrganizationMember.user_id == User.id)
        .filter(OrganizationMember.organization_id == ctx.organization_id)
    )
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(or_(User.full_name.ilike(term), User.email.ilike(term)))
    if role:
        q = q.filter(OrganizationMember.role == role)
    if membership_status:
        q = q.filter(OrganizationMember.membership_status == membership_status)

    rows = q.order_by(OrganizationMember.joined_at.asc()).all()
    return [_member_detail_out(m, u) for m, u in rows]


@router.patch("/members/{member_id}", response_model=OrganizationMemberDetailOut)
def update_member(
    member_id: int,
    payload: OrganizationMemberUpdateIn,
    ctx: OrgContext = Depends(require_permission(PERM_MEMBERS_MANAGE)),
    db: Session = Depends(get_db),
):
    member = (
        db.query(OrganizationMember)
        .filter(
            OrganizationMember.id == member_id,
            OrganizationMember.organization_id == ctx.organization_id,
        )
        .first()
    )
    if not member:
        raise HTTPException(status_code=404, detail="Member not found.")

    user = db.get(User, member.user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    # Guard against leaving the organization without an active Organization Admin
    def _other_active_admins() -> int:
        return int(
            db.query(func.count(OrganizationMember.id))
            .filter(
                OrganizationMember.organization_id == ctx.organization_id,
                OrganizationMember.id != member.id,
                OrganizationMember.role == ROLE_ORG_ADMIN,
                OrganizationMember.membership_status == "active",
            )
            .scalar()
            or 0
        )

    if payload.role is not None:
        if not is_valid_org_role(payload.role):
            raise HTTPException(
                status_code=400,
                detail="Invalid role. Must be org_admin, safety_officer, supervisor, or viewer.",
            )
        if member.role == ROLE_ORG_ADMIN and payload.role != ROLE_ORG_ADMIN and _other_active_admins() == 0:
            raise HTTPException(
                status_code=400,
                detail="Cannot demote the last active Organization Admin.",
            )
        old_role = member.role
        member.role = payload.role
        log_activity(
            db,
            action="member_role_changed",
            organization_id=ctx.organization_id,
            user_id=ctx.user.id,
            resource_type="member",
            resource_id=member.id,
            description=f"Changed role of {user.email} from {old_role} to {payload.role}.",
        )

    if payload.membership_status is not None:
        if payload.membership_status not in {"active", "deactivated"}:
            raise HTTPException(status_code=400, detail="Status must be 'active' or 'deactivated'.")
        if (
            member.role == ROLE_ORG_ADMIN
            and payload.membership_status == "deactivated"
            and _other_active_admins() == 0
        ):
            raise HTTPException(
                status_code=400,
                detail="Cannot deactivate the last active Organization Admin.",
            )
        member.membership_status = payload.membership_status
        action_name = "member_deactivated" if payload.membership_status == "deactivated" else "member_activated"
        log_activity(
            db,
            action=action_name,
            organization_id=ctx.organization_id,
            user_id=ctx.user.id,
            resource_type="member",
            resource_id=member.id,
            description=f"Set membership status of {user.email} to {payload.membership_status}.",
        )

    db.commit()
    db.refresh(member)
    return _member_detail_out(member, user)


@router.delete("/members/{member_id}")
def remove_member(
    member_id: int,
    ctx: OrgContext = Depends(require_permission(PERM_MEMBERS_MANAGE)),
    db: Session = Depends(get_db),
):
    member = (
        db.query(OrganizationMember)
        .filter(
            OrganizationMember.id == member_id,
            OrganizationMember.organization_id == ctx.organization_id,
        )
        .first()
    )
    if not member:
        raise HTTPException(status_code=404, detail="Member not found.")

    if member.role == ROLE_ORG_ADMIN and member.membership_status == "active":
        other_admins = (
            db.query(func.count(OrganizationMember.id))
            .filter(
                OrganizationMember.organization_id == ctx.organization_id,
                OrganizationMember.id != member.id,
                OrganizationMember.role == ROLE_ORG_ADMIN,
                OrganizationMember.membership_status == "active",
            )
            .scalar()
            or 0
        )
        if other_admins == 0:
            raise HTTPException(
                status_code=400,
                detail="Cannot remove the last active Organization Admin.",
            )

    user = db.get(User, member.user_id)
    email = user.email if user else f"user_id={member.user_id}"

    log_activity(
        db,
        action="member_removed",
        organization_id=ctx.organization_id,
        user_id=ctx.user.id,
        resource_type="member",
        resource_id=member.id,
        description=f"Removed {email} from organization.",
    )
    db.delete(member)
    db.commit()
    return {"status": "removed", "id": member_id}


# ==============================================================================
# INVITATIONS
# ==============================================================================


@router.post("/invitations", response_model=InvitationOut, status_code=status.HTTP_201_CREATED)
def create_invitation(
    payload: InvitationCreateIn,
    ctx: OrgContext = Depends(require_permission(PERM_MEMBERS_INVITE)),
    db: Session = Depends(get_db),
):
    if not is_valid_org_role(payload.role):
        raise HTTPException(
            status_code=400,
            detail="Invalid role. Must be org_admin, safety_officer, supervisor, or viewer.",
        )

    email_clean = payload.email.lower().strip()
    existing_user = db.query(User).filter(User.email == email_clean).first()
    if existing_user:
        existing_mem = (
            db.query(OrganizationMember)
            .filter(
                OrganizationMember.organization_id == ctx.organization_id,
                OrganizationMember.user_id == existing_user.id,
                OrganizationMember.membership_status == "active",
            )
            .first()
        )
        if existing_mem:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This user is already an active member of your organization.",
            )

    raw_token = new_invitation_token()
    token_hash = hash_token(raw_token)
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(hours=settings.invitation_expire_hours)

    inv = OrganizationInvitation(
        organization_id=ctx.organization_id,
        email=email_clean,
        role=payload.role,
        token_hash=token_hash,
        expires_at=expires_at,
        invited_by=ctx.user.id,
        created_at=now,
    )
    db.add(inv)
    db.flush()

    log_activity(
        db,
        action="user_invited",
        organization_id=ctx.organization_id,
        user_id=ctx.user.id,
        resource_type="invitation",
        resource_id=inv.id,
        description=f"Invited {email_clean} with role {payload.role}.",
    )
    db.commit()
    db.refresh(inv)

    invite_url = f"{settings.frontend_origin}/accept-invite?token={raw_token}"
    _send_invitation_email(
        email_clean,
        ctx.organization.name,
        ROLE_LABELS.get(payload.role, payload.role),
        invite_url,
    )

    return InvitationOut(
        id=inv.id,
        organization_id=inv.organization_id,
        email=inv.email,
        role=inv.role,
        role_label=ROLE_LABELS.get(inv.role, inv.role),
        status=_invitation_status(inv),
        expires_at=_as_utc(inv.expires_at) or expires_at,
        accepted_at=None,
        revoked_at=None,
        created_at=_as_utc(inv.created_at) or now,
        invited_by_email=ctx.user.email,
        invite_url=invite_url if settings.auth_dev_reset else None,
    )


@router.get("/invitations", response_model=list[InvitationOut])
def list_invitations(
    ctx: OrgContext = Depends(require_permission(PERM_MEMBERS_READ)),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(OrganizationInvitation, User)
        .outerjoin(User, OrganizationInvitation.invited_by == User.id)
        .filter(OrganizationInvitation.organization_id == ctx.organization_id)
        .order_by(OrganizationInvitation.created_at.desc())
        .all()
    )
    return [
        InvitationOut(
            id=inv.id,
            organization_id=inv.organization_id,
            email=inv.email,
            role=inv.role,
            role_label=ROLE_LABELS.get(inv.role, inv.role),
            status=_invitation_status(inv),
            expires_at=_as_utc(inv.expires_at) or datetime.now(timezone.utc),
            accepted_at=_as_utc(inv.accepted_at),
            revoked_at=_as_utc(inv.revoked_at),
            created_at=_as_utc(inv.created_at) or datetime.now(timezone.utc),
            invited_by_email=inviter.email if inviter else None,
            invite_url=None,  # Never expose raw tokens or hashes after creation
        )
        for inv, inviter in rows
    ]


@router.delete("/invitations/{invitation_id}")
def revoke_invitation(
    invitation_id: int,
    ctx: OrgContext = Depends(require_permission(PERM_MEMBERS_MANAGE)),
    db: Session = Depends(get_db),
):
    inv = (
        db.query(OrganizationInvitation)
        .filter(
            OrganizationInvitation.id == invitation_id,
            OrganizationInvitation.organization_id == ctx.organization_id,
        )
        .first()
    )
    if not inv:
        raise HTTPException(status_code=404, detail="Invitation not found.")
    if inv.accepted_at is not None:
        raise HTTPException(status_code=400, detail="Invitation has already been accepted.")

    inv.revoked_at = datetime.now(timezone.utc)
    log_activity(
        db,
        action="invitation_revoked",
        organization_id=ctx.organization_id,
        user_id=ctx.user.id,
        resource_type="invitation",
        resource_id=inv.id,
        description=f"Revoked invitation for {inv.email}.",
    )
    db.commit()
    return {"status": "revoked", "id": invitation_id}


@router.get("/invitations/preview", response_model=InvitationPreviewOut)
def preview_invitation(
    token: str = Query(..., min_length=16),
    db: Session = Depends(get_db),
):
    token_hash = hash_token(token)
    inv = (
        db.query(OrganizationInvitation)
        .filter(OrganizationInvitation.token_hash == token_hash)
        .first()
    )
    if not inv or _invitation_status(inv) != "pending":
        raise HTTPException(status_code=400, detail="Invitation link is invalid or has expired.")
    org = db.get(Organization, inv.organization_id)
    if not org or org.status != "active":
        raise HTTPException(status_code=400, detail="Organization is no longer active.")
    account_exists = db.query(User).filter(User.email == inv.email.lower()).first() is not None
    return InvitationPreviewOut(
        organization_name=org.name,
        organization_slug=org.slug,
        email=inv.email,
        role=inv.role,
        role_label=ROLE_LABELS.get(inv.role, inv.role),
        expires_at=_as_utc(inv.expires_at) or datetime.now(timezone.utc),
        account_exists=account_exists,
    )


@router.post("/invitations/accept", response_model=TokenOut)
def accept_invitation(
    payload: InvitationAcceptIn,
    request: Request,
    response: Response,
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    rate_limit_auth("accept_invite", request, limit=20, window_seconds=60)
    token_hash = hash_token(payload.token)
    now = datetime.now(timezone.utc)

    inv = (
        db.query(OrganizationInvitation)
        .filter(OrganizationInvitation.token_hash == token_hash)
        .first()
    )
    if not inv or inv.revoked_at is not None or inv.accepted_at is not None:
        raise HTTPException(status_code=400, detail="Invalid or already used invitation token.")

    exp = _as_utc(inv.expires_at)
    if exp and exp < now:
        raise HTTPException(status_code=400, detail="Invitation token has expired.")

    org = db.get(Organization, inv.organization_id)
    if not org or org.status != "active":
        raise HTTPException(status_code=403, detail="This organization is currently suspended.")

    user = db.query(User).filter(User.email == inv.email.lower().strip()).first()
    if user is None:
        if not payload.password or len(payload.password.strip()) < 8:
            raise HTTPException(
                status_code=400,
                detail="Please set a password (at least 8 characters with a letter and a number).",
            )
        if not any(c.isalpha() for c in payload.password) or not any(c.isdigit() for c in payload.password):
            raise HTTPException(
                status_code=400,
                detail="Password must include at least one letter and one number.",
            )
        user = User(
            email=inv.email.lower().strip(),
            full_name=(payload.full_name or "").strip(),
            password_hash=hash_password(payload.password),
            is_active=True,
            is_platform_admin=False,
            last_login=now,
            created_at=now,
            updated_at=now,
        )
        db.add(user)
        db.flush()
    else:
        if not user.is_active:
            raise HTTPException(status_code=403, detail="Your account is deactivated.")
        is_matching_session = current_user is not None and current_user.id == user.id
        password_ok = bool(payload.password) and verify_password(payload.password or "", user.password_hash)
        if not is_matching_session and not password_ok:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="An account already exists for this email. Please enter your password or sign in to accept this invitation.",
            )
        user.last_login = now

    existing_membership = (
        db.query(OrganizationMember)
        .filter(
            OrganizationMember.organization_id == org.id,
            OrganizationMember.user_id == user.id,
        )
        .first()
    )
    if existing_membership:
        existing_membership.role = inv.role
        existing_membership.membership_status = "active"
        existing_membership.joined_at = now
    else:
        db.add(
            OrganizationMember(
                organization_id=org.id,
                user_id=user.id,
                role=inv.role,
                membership_status="active",
                invited_at=inv.created_at,
                joined_at=now,
            )
        )

    inv.accepted_at = now
    log_activity(
        db,
        action="invitation_accepted",
        organization_id=org.id,
        user_id=user.id,
        resource_type="invitation",
        resource_id=inv.id,
        description=f"{user.email} accepted invitation and joined as {inv.role}.",
    )
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.email, organization_id=org.id, role=inv.role)
    set_session_cookie(response, token)
    user_out = build_user_out(user, db=db, active_org=org, active_role=inv.role)
    return TokenOut(
        access_token=token,
        token_type="bearer",
        user=user_out,
        active_organization=user_out.active_organization,
        active_role=inv.role,
        permissions=user_out.permissions,
        memberships=user_out.memberships,
        requires_org_selection=False,
    )


# ==============================================================================
# ORGANIZATION ACTIVITY LOGS
# ==============================================================================


@router.get("/activity-logs", response_model=list[ActivityLogOut])
def list_activity_logs(
    action: str | None = Query(default=None),
    search: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    ctx: OrgContext = Depends(require_permission(PERM_ACTIVITY_READ)),
    db: Session = Depends(get_db),
):
    q = (
        db.query(ActivityLog, User)
        .outerjoin(User, ActivityLog.user_id == User.id)
        .filter(ActivityLog.organization_id == ctx.organization_id)
    )
    if action:
        q = q.filter(ActivityLog.action == action)
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(
            or_(
                ActivityLog.description.ilike(term),
                ActivityLog.action.ilike(term),
                User.email.ilike(term),
            )
        )
    rows = q.order_by(ActivityLog.created_at.desc()).offset(offset).limit(limit).all()
    return [_activity_to_out(a, u, ctx.organization) for a, u in rows]
