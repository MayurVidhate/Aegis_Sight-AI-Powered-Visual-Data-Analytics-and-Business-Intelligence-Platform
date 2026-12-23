from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.deps import get_current_user, resolve_org_context
from app.models import Organization, OrganizationMember, PasswordResetToken, User
from app.permissions import ROLE_LABELS, ROLE_ORG_ADMIN, permissions_for_role
from app.schemas import (
    ForgotPasswordIn,
    ForgotPasswordOut,
    LoginIn,
    MembershipOut,
    OrganizationSummaryOut,
    RegisterIn,
    ResetPasswordIn,
    TokenOut,
    UserOut,
    UserUpdateIn,
)
from app.security import (
    create_access_token,
    hash_password,
    hash_token,
    new_reset_token,
    parse_token_claims,
    verify_password,
)
from app.services.audit import log_activity
from app.services.email import send_password_reset_email
from app.services.rate_limit import rate_limit_auth
from app.services.storage import get_or_create_settings, seed_rules

router = APIRouter(prefix="/api/auth", tags=["auth"])
_bearer = HTTPBearer(auto_error=False)


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def slugify_org_name(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    return slug[:100] or "organization"


def org_logo_url(org: Organization | None) -> str | None:
    if not org or not org.logo:
        return None
    return f"/api/organizations/me/logo?org_id={org.id}"


def build_org_summary(org: Organization) -> OrganizationSummaryOut:
    return OrganizationSummaryOut(
        id=org.id,
        name=org.name,
        slug=org.slug,
        industry=org.industry or "",
        logo_url=org_logo_url(org),
        status=org.status,
    )


def build_memberships_out(db: Session, user_id: int) -> list[MembershipOut]:
    rows = (
        db.query(OrganizationMember, Organization)
        .join(Organization, OrganizationMember.organization_id == Organization.id)
        .filter(
            OrganizationMember.user_id == user_id,
            OrganizationMember.membership_status == "active",
        )
        .order_by(OrganizationMember.id.asc())
        .all()
    )
    out: list[MembershipOut] = []
    for m, org in rows:
        out.append(
            MembershipOut(
                id=m.id,
                organization_id=org.id,
                organization_name=org.name,
                organization_slug=org.slug,
                organization_status=org.status,
                organization_logo_url=org_logo_url(org),
                role=m.role,
                role_label=ROLE_LABELS.get(m.role, m.role),
                membership_status=m.membership_status,
                joined_at=_as_utc(m.joined_at) or datetime.now(timezone.utc),
            )
        )
    return out


def build_user_out(
    user: User,
    db: Session | None = None,
    active_org: Organization | None = None,
    active_role: str | None = None,
) -> UserOut:
    memberships = build_memberships_out(db, user.id) if db is not None else []
    org_summary = build_org_summary(active_org) if active_org is not None else None
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name or "",
        created_at=_as_utc(user.created_at) or datetime.now(timezone.utc),
        is_active=bool(getattr(user, "is_active", True)),
        is_platform_admin=bool(getattr(user, "is_platform_admin", False)),
        last_login=_as_utc(getattr(user, "last_login", None)),
        active_organization=org_summary,
        active_role=active_role,
        permissions=permissions_for_role(active_role),
        memberships=memberships,
    )


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=settings.jwt_expire_minutes * 60,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=settings.session_cookie_name, path="/")


def _unique_slug(db: Session, base_name: str) -> str:
    base = slugify_org_name(base_name)
    slug = base
    suffix = 2
    while db.query(Organization).filter(Organization.slug == slug).first() is not None:
        slug = f"{base[:90]}-{suffix}"
        suffix += 1
    return slug


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
    """
    Legacy first-administrator bootstrap endpoint.
    Preserved for backward compatibility with single-user setup tests; disabled once any user exists.
    For multi-tenant company onboarding, use POST /api/organizations/register.
    """
    rate_limit_auth("register", request, limit=15, window_seconds=60)
    email_clean = payload.email.lower().strip()

    if db.bind is not None and db.bind.dialect.name == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))

    if db.query(User).first() is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator setup is already complete. Registration is disabled.",
        )

    now = datetime.now(timezone.utc)
    hashed = hash_password(payload.password)
    user = User(
        email=email_clean,
        full_name=payload.full_name.strip(),
        password_hash=hashed,
        is_active=True,
        is_platform_admin=False,
        last_login=now,
        created_at=now,
        updated_at=now,
    )
    db.add(user)
    db.flush()

    org = Organization(
        name="Default Organization",
        slug=_unique_slug(db, "aegis-default"),
        description="Initial Aegis Sight organization created during setup.",
        contact_email=email_clean,
        status="active",
        created_at=now,
        updated_at=now,
    )
    db.add(org)
    db.flush()

    membership = OrganizationMember(
        organization_id=org.id,
        user_id=user.id,
        role=ROLE_ORG_ADMIN,
        membership_status="active",
        joined_at=now,
    )
    db.add(membership)
    db.commit()
    db.refresh(user)
    db.refresh(org)

    get_or_create_settings(db, organization_id=org.id)
    seed_rules(db, organization_id=org.id)
    log_activity(
        db,
        action="organization_created",
        organization_id=org.id,
        user_id=user.id,
        resource_type="organization",
        resource_id=org.id,
        description=f"Initial organization '{org.name}' created by {user.email}.",
        commit=True,
    )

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


@router.post("/login", response_model=TokenOut)
def login(payload: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    rate_limit_auth("login", request, limit=30, window_seconds=60)
    email_clean = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email_clean).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not getattr(user, "is_active", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been deactivated. Contact your administrator.",
        )

    memberships = build_memberships_out(db, user.id)
    active_memberships = [m for m in memberships if m.organization_status == "active"]

    active_org: Organization | None = None
    active_role: str | None = None
    requires_selection = False

    if payload.organization_id is not None:
        chosen = next((m for m in memberships if m.organization_id == payload.organization_id), None)
        if not chosen:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not belong to the selected organization.",
            )
        if chosen.organization_status != "active":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This organization is currently suspended.",
            )
        active_org = db.get(Organization, chosen.organization_id)
        active_role = chosen.role
    elif active_memberships:
        first = active_memberships[0]
        active_org = db.get(Organization, first.organization_id)
        active_role = first.role
        requires_selection = len(active_memberships) > 1
    elif not user.is_platform_admin:
        # User belongs only to suspended organizations or has no active memberships
        if memberships and all(m.organization_status != "active" for m in memberships):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your organization is currently suspended. Contact platform support.",
            )

    user.last_login = datetime.now(timezone.utc)
    log_activity(
        db,
        action="user_login",
        organization_id=active_org.id if active_org else None,
        user_id=user.id,
        resource_type="user",
        resource_id=user.id,
        description=f"User {user.email} signed in.",
    )
    db.commit()
    db.refresh(user)

    token = create_access_token(
        user.id,
        user.email,
        organization_id=active_org.id if active_org else None,
        role=active_role,
    )
    if not requires_selection:
        set_session_cookie(response, token)
    user_out = build_user_out(user, db=db, active_org=active_org, active_role=active_role)
    return TokenOut(
        access_token=token,
        token_type="bearer",
        user=user_out,
        active_organization=user_out.active_organization,
        active_role=active_role,
        permissions=user_out.permissions,
        memberships=user_out.memberships,
        requires_org_selection=requires_selection,
    )


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
):
    raw_token = None
    if credentials and credentials.scheme.lower() == "bearer":
        raw_token = credentials.credentials
    else:
        raw_token = request.cookies.get(settings.session_cookie_name)
    if raw_token:
        claims = parse_token_claims(raw_token)
        if claims:
            log_activity(
                db,
                action="user_logout",
                organization_id=claims.get("org_id"),
                user_id=claims.get("user_id"),
                resource_type="user",
                resource_id=claims.get("user_id"),
                description="User signed out.",
                commit=True,
            )
    clear_session_cookie(response)
    return {"status": "ok"}


@router.get("/me", response_model=UserOut)
def me(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    active_org: Organization | None = None
    active_role: str | None = None
    try:
        ctx = resolve_org_context(request, current_user, db, credentials)
        active_org = ctx.organization
        active_role = ctx.role
    except HTTPException:
        # Platform admins or newly created users without active org membership can still inspect /me
        if not current_user.is_platform_admin:
            memberships = build_memberships_out(db, current_user.id)
            if memberships and all(m.organization_status != "active" for m in memberships):
                raise
    return build_user_out(current_user, db=db, active_org=active_org, active_role=active_role)


@router.put("/profile", response_model=UserOut)
def update_profile(
    payload: UserUpdateIn,
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()

    if payload.new_password:
        if not payload.current_password or not verify_password(
            payload.current_password, current_user.password_hash
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Current password is incorrect.",
            )
        current_user.password_hash = hash_password(payload.new_password)

    current_user.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(current_user)

    active_org = None
    active_role = None
    try:
        ctx = resolve_org_context(request, current_user, db, credentials)
        active_org = ctx.organization
        active_role = ctx.role
    except HTTPException:
        pass
    return build_user_out(current_user, db=db, active_org=active_org, active_role=active_role)


@router.post("/forgot-password", response_model=ForgotPasswordOut)
def forgot_password(payload: ForgotPasswordIn, request: Request, db: Session = Depends(get_db)):
    rate_limit_auth("forgot_password", request, limit=15, window_seconds=60)
    email_clean = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email_clean).first()
    reset_url: str | None = None

    if user and getattr(user, "is_active", True):
        raw_token = new_reset_token()
        token_hash = hash_token(raw_token)
        expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
        reset_entry = PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        db.add(reset_entry)
        db.commit()

        reset_url = f"{settings.frontend_origin}/reset-password?token={raw_token}"
        send_password_reset_email(user.email, reset_url)

    return ForgotPasswordOut(
        message="If an account exists with that email, a password reset link has been dispatched.",
        reset_url=reset_url if settings.auth_dev_reset else None,
    )


@router.post("/reset-password")
def reset_password(payload: ResetPasswordIn, request: Request, db: Session = Depends(get_db)):
    rate_limit_auth("reset_password", request, limit=15, window_seconds=60)
    token_hash = hash_token(payload.token)
    now = datetime.now(timezone.utc)
    entry = (
        db.query(PasswordResetToken)
        .filter(PasswordResetToken.token_hash == token_hash, PasswordResetToken.used_at.is_(None))
        .first()
    )
    if not entry:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset token.",
        )

    expires_at = _as_utc(entry.expires_at)
    if expires_at and expires_at < now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset token.",
        )

    user = db.get(User, entry.user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    user.password_hash = hash_password(payload.new_password)
    user.updated_at = now
    entry.used_at = now
    db.commit()

    return {"status": "ok", "message": "Password updated successfully. You can now log in."}
