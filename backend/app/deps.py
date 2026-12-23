from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Organization, OrganizationMember, User
from app.permissions import role_has_permission
from app.security import parse_token_claims
from app.services.detector import Detector, YOLODetector

_detector: Detector | None = None
_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class OrgContext:
    organization: Organization
    membership: OrganizationMember
    role: str
    user: User

    @property
    def organization_id(self) -> int:
        return self.organization.id


def get_detector() -> Detector:
    global _detector
    if _detector is None:
        _detector = YOLODetector()
    return _detector


def set_detector(detector: Detector) -> None:
    global _detector
    _detector = detector


def detector_from_app(request: Request) -> Detector:
    return getattr(request.app.state, "detector", get_detector())


def _extract_raw_token(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None,
    *,
    allow_cookie: bool = False,
) -> str | None:
    if credentials is not None and credentials.scheme.lower() == "bearer":
        return credentials.credentials
    if allow_cookie:
        cookie_name = getattr(settings, "session_cookie_name", "aegis_session")
        cookie_token = request.cookies.get(cookie_name)
        if cookie_token:
            return cookie_token
    return None


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    raw_token = _extract_raw_token(request, credentials, allow_cookie=False)
    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated.")
    claims = parse_token_claims(raw_token)
    if not claims:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token.")
    user = db.get(User, claims["user_id"])
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found.")
    if not getattr(user, "is_active", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been deactivated. Contact your administrator.",
        )
    return user


def get_current_user_media(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    """
    Authenticates read-only media/logo GET requests via Authorization Bearer header
    OR the HttpOnly SameSite=Lax session cookie so browser <img> tags stay protected.
    """
    raw_token = _extract_raw_token(request, credentials, allow_cookie=True)
    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated.")
    claims = parse_token_claims(raw_token)
    if not claims:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token.")
    user = db.get(User, claims["user_id"])
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found.")
    if not getattr(user, "is_active", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been deactivated. Contact your administrator.",
        )
    return user


def get_optional_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User | None:
    raw_token = _extract_raw_token(request, credentials)
    if not raw_token:
        return None
    claims = parse_token_claims(raw_token)
    if not claims:
        return None
    user = db.get(User, claims["user_id"])
    if user is None or not getattr(user, "is_active", True):
        return None
    return user


def resolve_org_context(
    request: Request,
    current_user: User,
    db: Session,
    credentials: HTTPAuthorizationCredentials | None = None,
) -> OrgContext:
    """
    Resolves and strictly validates the authenticated user's active organization context.
    Priority:
      1. X-Organization-Id header (always validated against DB membership)
      2. org_id claim in JWT token
      3. User's first active organization membership (backward compatibility for legacy tokens)
    """
    target_org_id: int | None = None

    header_val = request.headers.get("X-Organization-Id") or request.headers.get("x-organization-id")
    if header_val:
        try:
            target_org_id = int(header_val.strip())
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid X-Organization-Id header.",
            )
    else:
        raw_token = _extract_raw_token(request, credentials)
        if raw_token:
            claims = parse_token_claims(raw_token)
            if claims and claims.get("org_id") is not None:
                target_org_id = int(claims["org_id"])

    if target_org_id is None:
        membership = (
            db.query(OrganizationMember)
            .join(Organization, OrganizationMember.organization_id == Organization.id)
            .filter(
                OrganizationMember.user_id == current_user.id,
                OrganizationMember.membership_status == "active",
            )
            .order_by(OrganizationMember.id.asc())
            .first()
        )
        if not membership:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not belong to any active organization.",
            )
        target_org_id = membership.organization_id
    else:
        membership = (
            db.query(OrganizationMember)
            .filter(
                OrganizationMember.organization_id == target_org_id,
                OrganizationMember.user_id == current_user.id,
            )
            .first()
        )
        if not membership or membership.membership_status != "active":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have active membership in the requested organization.",
            )

    org = db.get(Organization, target_org_id)
    if not org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found.")

    if org.status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This organization is currently suspended. Contact platform support.",
        )

    return OrgContext(
        organization=org,
        membership=membership,
        role=membership.role,
        user=current_user,
    )


def get_org_context(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrgContext:
    return resolve_org_context(request, current_user, db, credentials)


def get_current_organization(ctx: OrgContext = Depends(get_org_context)) -> Organization:
    return ctx.organization


def require_role(*allowed_roles: str):
    allowed = set(allowed_roles)

    def _checker(ctx: OrgContext = Depends(get_org_context)) -> OrgContext:
        if ctx.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have the required role to perform this action.",
            )
        return ctx

    return _checker


def require_permission(permission: str):
    def _checker(ctx: OrgContext = Depends(get_org_context)) -> OrgContext:
        if not role_has_permission(ctx.role, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action.",
            )
        return ctx

    return _checker


def require_platform_admin(current_user: User = Depends(get_current_user)) -> User:
    if not getattr(current_user, "is_platform_admin", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform administrator privileges are required.",
        )
    return current_user
