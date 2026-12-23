import logging
import os
from pathlib import Path

# Ensure Matplotlib uses a local workspace cache folder
_data_dir = Path(__file__).resolve().parent.parent / "data"
os.environ.setdefault("MPLCONFIGDIR", str(_data_dir / ".mpl"))

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.config import RESULT_DIR, ensure_directories, settings
from app.database import SessionLocal, engine, get_db
from app.deps import get_current_user, get_current_user_media, get_detector
from app.models import Organization, OrganizationMember, User
from app.routers import (
    agent,
    auth,
    dashboard,
    documents,
    jobs,
    organizations,
    platform,
    reports,
    settings as settings_router,
    violations,
)
from app.services.db_migration import DEFAULT_ORG_SLUG, run_schema_migrations
from app.services.storage import ensure_within_dir, get_or_create_settings, seed_rules
from app.services.vector_store import migrate_legacy_vectors_to_org

logger = logging.getLogger("aegis_sight.main")

ensure_directories()

# Run safe, backup-first, idempotent schema and data migrations
try:
    migration_info = run_schema_migrations(engine, create_backup=True)
    if migration_info.get("schema_changes") or (migration_info.get("backfill") or {}).get("migrated"):
        logger.info("Multi-organization migration completed: %s", migration_info)
except Exception as exc:
    logger.exception("Schema migration failed during startup: %s", exc)
    raise

with SessionLocal() as db:
    default_org = db.query(Organization).filter(Organization.slug == DEFAULT_ORG_SLUG).first()
    if default_org:
        get_or_create_settings(db, organization_id=default_org.id)
        seed_rules(db, organization_id=default_org.id)
        try:
            migrate_legacy_vectors_to_org(default_org.id)
        except Exception as exc:
            logger.warning("Legacy vector migration skipped/deferred: %s", exc)
    else:
        get_or_create_settings(db)
        seed_rules(db)

app = FastAPI(title=settings.app_name, version="2.0.0")
app.state.detector = get_detector()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(organizations.router)
app.include_router(platform.router)
app.include_router(dashboard.router, dependencies=[Depends(get_current_user)])
app.include_router(jobs.router, dependencies=[Depends(get_current_user)])
app.include_router(violations.router, dependencies=[Depends(get_current_user)])
app.include_router(reports.router, dependencies=[Depends(get_current_user)])
app.include_router(settings_router.router, dependencies=[Depends(get_current_user)])
app.include_router(documents.router, dependencies=[Depends(get_current_user)])
app.include_router(agent.router, dependencies=[Depends(get_current_user)])


@app.get(f"{settings.public_media_prefix}/{{media_path:path}}")
def serve_protected_media(
    media_path: str,
    current_user: User = Depends(get_current_user_media),
    db: Session = Depends(get_db),
):
    """
    Serves detection evidence and agent media strictly inside an authenticated,
    organization-verified boundary (replaces public StaticFiles mount).
    """
    parts = [p for p in Path(media_path).parts if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid media path.")

    if len(parts) == 2 and parts[0].startswith("org_"):
        try:
            org_id = int(parts[0].replace("org_", "", 1))
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid media path.")

        membership = (
            db.query(OrganizationMember)
            .filter(
                OrganizationMember.organization_id == org_id,
                OrganizationMember.user_id == current_user.id,
                OrganizationMember.membership_status == "active",
            )
            .first()
        )
        if not membership and not current_user.is_platform_admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
        if membership:
            org = db.get(Organization, org_id)
            if not org or org.status != "active":
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Organization is suspended.")

        base = RESULT_DIR / f"org_{org_id}"
        target = ensure_within_dir(base, base / parts[1])
        if not target.is_file():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media file not found.")
        return FileResponse(str(target))

    # Legacy root-level evidence files: restrict to default organization members (or platform admin)
    if len(parts) == 1:
        default_org = db.query(Organization).filter(Organization.slug == DEFAULT_ORG_SLUG).first()
        if not current_user.is_platform_admin:
            if not default_org:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media file not found.")
            membership = (
                db.query(OrganizationMember)
                .filter(
                    OrganizationMember.organization_id == default_org.id,
                    OrganizationMember.user_id == current_user.id,
                    OrganizationMember.membership_status == "active",
                )
                .first()
            )
            if not membership:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
        target = ensure_within_dir(RESULT_DIR, RESULT_DIR / parts[0])
        if not target.is_file():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media file not found.")
        return FileResponse(str(target))

    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media file not found.")


@app.get("/api/health")
def health():
    return {"status": "ok"}
