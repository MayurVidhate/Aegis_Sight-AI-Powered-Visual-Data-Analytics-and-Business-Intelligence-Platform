from __future__ import annotations

import logging
import re
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models import ActivityLog

logger = logging.getLogger("aegis_sight.audit")

# Patterns that must never be persisted verbatim in audit descriptions
_SECRET_PATTERNS = (
    re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE),
    re.compile(r"(password[\"']?\s*[:=]\s*[\"']?)[^\"',\s]+", re.IGNORECASE),
    re.compile(r"(token[\"']?\s*[:=]\s*[\"']?)[^\"',\s]+", re.IGNORECASE),
    re.compile(r"(secret[\"']?\s*[:=]\s*[\"']?)[^\"',\s]+", re.IGNORECASE),
)


def _sanitize_text(text: str) -> str:
    cleaned = text or ""
    for pat in _SECRET_PATTERNS:
        cleaned = pat.sub(r"\1[REDACTED]", cleaned)
    return cleaned[:1000]


def log_activity(
    db: Session,
    *,
    action: str,
    organization_id: int | None = None,
    user_id: int | None = None,
    resource_type: str = "",
    resource_id: str | int | None = None,
    description: str = "",
    commit: bool = False,
) -> ActivityLog | None:
    """
    Records an audit event in activity_logs while sanitizing any potential secrets.
    Set commit=True only when calling outside an active transaction you want to keep atomic.
    """
    try:
        entry = ActivityLog(
            organization_id=organization_id,
            user_id=user_id,
            action=str(action)[:80],
            resource_type=str(resource_type)[:64],
            resource_id=str(resource_id)[:120] if resource_id is not None else None,
            description=_sanitize_text(description),
            created_at=datetime.now(timezone.utc),
        )
        db.add(entry)
        if commit:
            db.commit()
            db.refresh(entry)
        else:
            db.flush()
        return entry
    except Exception as exc:
        logger.warning("Failed to record activity log '%s': %s", action, exc)
        if commit:
            try:
                db.rollback()
            except Exception:
                pass
        return None
