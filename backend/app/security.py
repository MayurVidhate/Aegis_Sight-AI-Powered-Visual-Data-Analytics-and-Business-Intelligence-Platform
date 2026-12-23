from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
from jose import JWTError, jwt

from app.config import settings


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(
    user_id: int,
    email: str,
    organization_id: int | None = None,
    role: str | None = None,
) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    payload: dict[str, object] = {"sub": str(user_id), "email": email, "exp": expire}
    if organization_id is not None:
        payload["org_id"] = int(organization_id)
    if role is not None:
        payload["role"] = str(role)
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    return jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])


def parse_token_claims(token: str) -> dict | None:
    try:
        payload = decode_access_token(token)
    except JWTError:
        return None
    sub = payload.get("sub")
    if not sub:
        return None
    try:
        user_id = int(sub)
    except (TypeError, ValueError):
        return None
    org_id_raw = payload.get("org_id")
    org_id: int | None = None
    if org_id_raw is not None:
        try:
            org_id = int(org_id_raw)
        except (TypeError, ValueError):
            org_id = None
    return {
        "user_id": user_id,
        "email": payload.get("email"),
        "org_id": org_id,
        "role": payload.get("role"),
    }


def parse_user_id(token: str) -> int | None:
    claims = parse_token_claims(token)
    return claims["user_id"] if claims else None


def new_reset_token() -> str:
    return secrets.token_urlsafe(32)


def new_invitation_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
