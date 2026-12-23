from __future__ import annotations

"""Safe, idempotent, backup-first SQLite migration for multi-organization Aegis Sight."""

import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from app.database import Base
from app.models import (
    ActivityLog,
    AgentConversation,
    AgentEvaluationRecord,
    AppSetting,
    DetectionJob,
    DocumentChunk,
    Organization,
    OrganizationMember,
    SafetyDocument,
    SafetyIncident,
    SafetyRule,
    SearchQueryLog,
    User,
    Violation,
)
from app.permissions import ROLE_ORG_ADMIN

logger = logging.getLogger("aegis_sight.db_migration")

DEFAULT_ORG_SLUG = "aegis-default"
DEFAULT_ORG_NAME = "Aegis Sight Default Organization"


def _sqlite_db_path(engine: Engine) -> Path | None:
    url = str(engine.url)
    if not url.startswith("sqlite:///"):
        return None
    raw = url.replace("sqlite:///", "", 1)
    if raw == ":memory:" or not raw:
        return None
    p = Path(raw)
    return p if p.exists() else None


def backup_sqlite_database(engine: Engine) -> Path | None:
    """Creates a timestamped backup copy of the SQLite database file before migrating."""
    db_path = _sqlite_db_path(engine)
    if db_path is None:
        return None
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_path = db_path.with_name(f"{db_path.name}.bak_multitenant_{stamp}")
    if not backup_path.exists():
        shutil.copy2(db_path, backup_path)
        logger.info("Created SQLite backup before migration: %s", backup_path)
    return backup_path


def _existing_columns(engine: Engine, table_name: str) -> set[str]:
    insp = inspect(engine)
    if table_name not in insp.get_table_names():
        return set()
    return {col["name"] for col in insp.get_columns(table_name)}


def _has_legacy_rule_key_unique(engine: Engine) -> bool:
    """Detects whether safety_rules still has a single-column UNIQUE constraint on rule_key."""
    if engine.dialect.name != "sqlite":
        return False
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT sql FROM sqlite_master WHERE type='table' AND name='safety_rules'")
        ).fetchone()
    if not row or not row[0]:
        return False
    sql_text = str(row[0]).upper()
    # If the composite constraint already exists, it is migrated
    if "UQ_ORG_RULE_KEY" in sql_text or ("UNIQUE" in sql_text and "ORGANIZATION_ID" in sql_text and "RULE_KEY" in sql_text):
        return False
    # Check sqlite autoindexes for single-column unique on rule_key
    with engine.connect() as conn:
        idx_rows = conn.execute(text("PRAGMA index_list('safety_rules')")).fetchall()
        for idx in idx_rows:
            # idx: (seq, name, unique, origin, partial)
            if idx[2] == 1:
                cols = conn.execute(text(f"PRAGMA index_info('{idx[1]}')")).fetchall()
                col_names = [c[2] for c in cols]
                if col_names == ["rule_key"]:
                    return True
    return False


def _migrate_safety_rules_table(engine: Engine) -> None:
    """Rebuilds safety_rules in SQLite to replace UNIQUE(rule_key) with UNIQUE(organization_id, rule_key)."""
    logger.info("Migrating safety_rules table to composite unique constraint (organization_id, rule_key)...")
    with engine.begin() as conn:
        conn.execute(text("PRAGMA foreign_keys = OFF"))
        conn.execute(text("DROP TABLE IF EXISTS safety_rules_new"))
        conn.execute(
            text(
                """
                CREATE TABLE safety_rules_new (
                    id INTEGER NOT NULL PRIMARY KEY,
                    organization_id INTEGER REFERENCES organizations(id) ON DELETE CASCADE,
                    name VARCHAR(120) NOT NULL,
                    rule_key VARCHAR(64) NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    class_aliases TEXT NOT NULL,
                    person_aliases TEXT NOT NULL,
                    enabled BOOLEAN NOT NULL DEFAULT 1,
                    severity VARCHAR(32) NOT NULL DEFAULT 'high',
                    CONSTRAINT uq_org_rule_key UNIQUE (organization_id, rule_key)
                )
                """
            )
        )
        cols = _existing_columns(engine, "safety_rules")
        if "organization_id" in cols:
            conn.execute(
                text(
                    """
                    INSERT INTO safety_rules_new
                        (id, organization_id, name, rule_key, description, class_aliases, person_aliases, enabled, severity)
                    SELECT id, organization_id, name, rule_key, description, class_aliases, person_aliases, enabled, severity
                    FROM safety_rules
                    """
                )
            )
        else:
            conn.execute(
                text(
                    """
                    INSERT INTO safety_rules_new
                        (id, organization_id, name, rule_key, description, class_aliases, person_aliases, enabled, severity)
                    SELECT id, NULL, name, rule_key, description, class_aliases, person_aliases, enabled, severity
                    FROM safety_rules
                    """
                )
            )
        conn.execute(text("DROP TABLE safety_rules"))
        conn.execute(text("ALTER TABLE safety_rules_new RENAME TO safety_rules"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_safety_rules_organization_id ON safety_rules (organization_id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_safety_rules_rule_key ON safety_rules (rule_key)"))
        conn.execute(text("PRAGMA foreign_keys = ON"))


def _add_column_if_missing(engine: Engine, table: str, column: str, ddl_type: str) -> bool:
    cols = _existing_columns(engine, table)
    if not cols or column in cols:
        return False
    with engine.begin() as conn:
        conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl_type}"))
    logger.info("Added column %s.%s", table, column)
    return True


def _ensure_index(engine: Engine, index_name: str, table: str, column: str, unique: bool = False) -> None:
    cols = _existing_columns(engine, table)
    if column not in cols:
        return
    u = "UNIQUE " if unique else ""
    with engine.begin() as conn:
        conn.execute(text(f"CREATE {u}INDEX IF NOT EXISTS {index_name} ON {table} ({column})"))


def needs_migration(engine: Engine) -> bool:
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    required_tables = {"organizations", "organization_members", "organization_invitations", "activity_logs"}
    if not required_tables.issubset(tables):
        return True
    column_checks = [
        ("users", "is_active"),
        ("users", "is_platform_admin"),
        ("users", "last_login"),
        ("app_settings", "organization_id"),
        ("safety_rules", "organization_id"),
        ("detection_jobs", "organization_id"),
        ("detection_jobs", "created_by"),
        ("violations", "organization_id"),
        ("violations", "reviewed_by"),
        ("safety_documents", "organization_id"),
        ("document_chunks", "organization_id"),
        ("search_query_logs", "organization_id"),
        ("agent_conversations", "organization_id"),
        ("safety_incidents", "organization_id"),
        ("agent_evaluations", "organization_id"),
    ]
    for tbl, col in column_checks:
        if tbl in tables and col not in _existing_columns(engine, tbl):
            return True
    if _has_legacy_rule_key_unique(engine):
        return True
    return False


def _get_or_create_default_org(db: Session) -> Organization:
    org = db.query(Organization).filter(Organization.slug == DEFAULT_ORG_SLUG).first()
    if org:
        return org
    org = Organization(
        name=DEFAULT_ORG_NAME,
        slug=DEFAULT_ORG_SLUG,
        description="Default organization migrated from single-user Aegis Sight installation.",
        industry="General Workplace Safety",
        contact_email="admin@aegis-sight.local",
        status="active",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db.add(org)
    db.flush()
    db.add(
        ActivityLog(
            organization_id=org.id,
            user_id=None,
            action="organization_migrated",
            resource_type="organization",
            resource_id=str(org.id),
            description="Created default organization during multi-tenant database migration.",
            created_at=datetime.now(timezone.utc),
        )
    )
    return org


def backfill_default_organization(db: Session) -> dict[str, Any]:
    """
    Ensures all legacy rows without organization_id are assigned to the default organization
    and all existing users without any membership become org_admin of the default organization.
    """
    # Check if there is ANY legacy unowned data or user without membership
    existing_users = db.query(User).all()
    unscoped_tables = [
        AppSetting,
        SafetyRule,
        DetectionJob,
        Violation,
        SafetyDocument,
        DocumentChunk,
        SearchQueryLog,
        AgentConversation,
        SafetyIncident,
        AgentEvaluationRecord,
    ]
    has_unscoped = any(db.query(model).filter(model.organization_id.is_(None)).first() is not None for model in unscoped_tables)
    has_orgless_user = any(
        db.query(OrganizationMember).filter(OrganizationMember.user_id == u.id).first() is None
        for u in existing_users
    )

    if not has_unscoped and not has_orgless_user:
        return {"migrated": False, "default_org_id": None, "updated_counts": {}}

    org = _get_or_create_default_org(db)
    updated_counts: dict[str, int] = {}

    for model in unscoped_tables:
        cnt = (
            db.query(model)
            .filter(model.organization_id.is_(None))
            .update({model.organization_id: org.id}, synchronize_session=False)
        )
        if cnt:
            updated_counts[model.__tablename__] = int(cnt)

    enrolled_users = 0
    for u in existing_users:
        existing_membership = (
            db.query(OrganizationMember)
            .filter(
                OrganizationMember.organization_id == org.id,
                OrganizationMember.user_id == u.id,
            )
            .first()
        )
        if not existing_membership:
            db.add(
                OrganizationMember(
                    organization_id=org.id,
                    user_id=u.id,
                    role=ROLE_ORG_ADMIN,
                    membership_status="active",
                    joined_at=datetime.now(timezone.utc),
                )
            )
            enrolled_users += 1

    if enrolled_users:
        updated_counts["organization_members"] = enrolled_users

    db.commit()
    return {"migrated": True, "default_org_id": org.id, "updated_counts": updated_counts}


def run_schema_migrations(engine: Engine, create_backup: bool = True) -> dict[str, Any]:
    """
    Runs safe, idempotent schema and data migrations on the given SQLAlchemy engine.
    Creates a timestamped backup of SQLite databases before making changes.
    """
    backup_path: Path | None = None
    will_migrate = needs_migration(engine)

    if will_migrate and create_backup:
        backup_path = backup_sqlite_database(engine)

    # 1. Create any missing tables cleanly
    Base.metadata.create_all(bind=engine)

    # 2. Add new columns to existing tables if absent
    changes = 0
    changes += int(_add_column_if_missing(engine, "users", "is_active", "BOOLEAN NOT NULL DEFAULT 1"))
    changes += int(_add_column_if_missing(engine, "users", "is_platform_admin", "BOOLEAN NOT NULL DEFAULT 0"))
    changes += int(_add_column_if_missing(engine, "users", "last_login", "DATETIME"))

    changes += int(_add_column_if_missing(engine, "app_settings", "organization_id", "INTEGER"))
    changes += int(_add_column_if_missing(engine, "safety_rules", "organization_id", "INTEGER"))
    changes += int(_add_column_if_missing(engine, "detection_jobs", "organization_id", "INTEGER"))
    changes += int(_add_column_if_missing(engine, "detection_jobs", "created_by", "INTEGER"))
    changes += int(_add_column_if_missing(engine, "violations", "organization_id", "INTEGER"))
    changes += int(_add_column_if_missing(engine, "violations", "reviewed_by", "INTEGER"))
    changes += int(_add_column_if_missing(engine, "safety_documents", "organization_id", "INTEGER"))
    changes += int(_add_column_if_missing(engine, "document_chunks", "organization_id", "INTEGER"))
    changes += int(_add_column_if_missing(engine, "search_query_logs", "organization_id", "INTEGER"))
    changes += int(_add_column_if_missing(engine, "agent_conversations", "organization_id", "INTEGER"))
    changes += int(_add_column_if_missing(engine, "safety_incidents", "organization_id", "INTEGER"))
    changes += int(_add_column_if_missing(engine, "agent_evaluations", "organization_id", "INTEGER"))

    # 3. Replace legacy single-column UNIQUE on safety_rules.rule_key with composite unique
    if _has_legacy_rule_key_unique(engine):
        _migrate_safety_rules_table(engine)
        changes += 1

    # 4. Ensure indexes exist
    _ensure_index(engine, "ix_app_settings_organization_id", "app_settings", "organization_id", unique=True)
    _ensure_index(engine, "ix_detection_jobs_organization_id", "detection_jobs", "organization_id")
    _ensure_index(engine, "ix_violations_organization_id", "violations", "organization_id")
    _ensure_index(engine, "ix_safety_documents_organization_id", "safety_documents", "organization_id")
    _ensure_index(engine, "ix_document_chunks_organization_id", "document_chunks", "organization_id")
    _ensure_index(engine, "ix_search_query_logs_organization_id", "search_query_logs", "organization_id")
    _ensure_index(engine, "ix_agent_conversations_organization_id", "agent_conversations", "organization_id")
    _ensure_index(engine, "ix_safety_incidents_organization_id", "safety_incidents", "organization_id")
    _ensure_index(engine, "ix_agent_evaluations_organization_id", "agent_evaluations", "organization_id")

    # 5. Backfill legacy data into default organization
    LocalSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    with LocalSession() as db:
        backfill = backfill_default_organization(db)

    return {
        "schema_changes": changes,
        "backup_path": str(backup_path) if backup_path else None,
        "backfill": backfill,
    }


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    from app.database import engine

    result = run_schema_migrations(engine, create_backup=True)
    print("Migration result:", result)


if __name__ == "__main__":
    main()
