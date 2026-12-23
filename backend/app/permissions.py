from __future__ import annotations

"""Centralized Role-Based Access Control (RBAC) definitions for Aegis Sight."""

ROLE_ORG_ADMIN = "org_admin"
ROLE_SAFETY_OFFICER = "safety_officer"
ROLE_SUPERVISOR = "supervisor"
ROLE_VIEWER = "viewer"

ALL_ORG_ROLES: tuple[str, ...] = (
    ROLE_ORG_ADMIN,
    ROLE_SAFETY_OFFICER,
    ROLE_SUPERVISOR,
    ROLE_VIEWER,
)

ROLE_LABELS: dict[str, str] = {
    ROLE_ORG_ADMIN: "Organization Admin",
    ROLE_SAFETY_OFFICER: "Safety Officer",
    ROLE_SUPERVISOR: "Supervisor",
    ROLE_VIEWER: "Viewer",
}

# Permission constants
PERM_ORG_READ = "org:read"
PERM_ORG_UPDATE = "org:update"
PERM_MEMBERS_READ = "members:read"
PERM_MEMBERS_INVITE = "members:invite"
PERM_MEMBERS_MANAGE = "members:manage"
PERM_ACTIVITY_READ = "activity_logs:read"
PERM_DASHBOARD_READ = "dashboard:read"
PERM_JOBS_READ = "jobs:read"
PERM_JOBS_CREATE = "jobs:create"
PERM_VIOLATIONS_READ = "violations:read"
PERM_VIOLATIONS_REVIEW = "violations:review"
PERM_INCIDENTS_READ = "incidents:read"
PERM_INCIDENTS_CREATE = "incidents:create"
PERM_INCIDENTS_REVIEW = "incidents:review"
PERM_DOCUMENTS_READ = "documents:read"
PERM_DOCUMENTS_UPLOAD = "documents:upload"
PERM_DOCUMENTS_DELETE = "documents:delete"
PERM_KNOWLEDGE_SEARCH = "knowledge:search"
PERM_AGENT_USE = "agent:use"
PERM_AGENT_READ = "agent:read"
PERM_REPORTS_READ = "reports:read"
PERM_SETTINGS_READ = "settings:read"
PERM_SETTINGS_UPDATE = "settings:update"
PERM_RULES_READ = "rules:read"
PERM_RULES_UPDATE = "rules:update"

# Role -> set of granted permissions
ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    ROLE_ORG_ADMIN: frozenset(
        {
            PERM_ORG_READ,
            PERM_ORG_UPDATE,
            PERM_MEMBERS_READ,
            PERM_MEMBERS_INVITE,
            PERM_MEMBERS_MANAGE,
            PERM_ACTIVITY_READ,
            PERM_DASHBOARD_READ,
            PERM_JOBS_READ,
            PERM_JOBS_CREATE,
            PERM_VIOLATIONS_READ,
            PERM_VIOLATIONS_REVIEW,
            PERM_INCIDENTS_READ,
            PERM_INCIDENTS_CREATE,
            PERM_INCIDENTS_REVIEW,
            PERM_DOCUMENTS_READ,
            PERM_DOCUMENTS_UPLOAD,
            PERM_DOCUMENTS_DELETE,
            PERM_KNOWLEDGE_SEARCH,
            PERM_AGENT_USE,
            PERM_AGENT_READ,
            PERM_REPORTS_READ,
            PERM_SETTINGS_READ,
            PERM_SETTINGS_UPDATE,
            PERM_RULES_READ,
            PERM_RULES_UPDATE,
        }
    ),
    ROLE_SAFETY_OFFICER: frozenset(
        {
            PERM_ORG_READ,
            PERM_DASHBOARD_READ,
            PERM_JOBS_READ,
            PERM_JOBS_CREATE,
            PERM_VIOLATIONS_READ,
            PERM_VIOLATIONS_REVIEW,
            PERM_INCIDENTS_READ,
            PERM_INCIDENTS_CREATE,
            PERM_INCIDENTS_REVIEW,
            PERM_DOCUMENTS_READ,
            PERM_DOCUMENTS_UPLOAD,
            PERM_DOCUMENTS_DELETE,
            PERM_KNOWLEDGE_SEARCH,
            PERM_AGENT_USE,
            PERM_AGENT_READ,
            PERM_REPORTS_READ,
            PERM_SETTINGS_READ,
            PERM_RULES_READ,
        }
    ),
    ROLE_SUPERVISOR: frozenset(
        {
            PERM_ORG_READ,
            PERM_DASHBOARD_READ,
            PERM_JOBS_READ,
            PERM_VIOLATIONS_READ,
            PERM_VIOLATIONS_REVIEW,
            PERM_INCIDENTS_READ,
            PERM_INCIDENTS_REVIEW,
            PERM_DOCUMENTS_READ,
            PERM_KNOWLEDGE_SEARCH,
            PERM_AGENT_READ,
            PERM_REPORTS_READ,
            PERM_SETTINGS_READ,
            PERM_RULES_READ,
        }
    ),
    ROLE_VIEWER: frozenset(
        {
            PERM_ORG_READ,
            PERM_DASHBOARD_READ,
            PERM_JOBS_READ,
            PERM_VIOLATIONS_READ,
            PERM_INCIDENTS_READ,
            PERM_DOCUMENTS_READ,
            PERM_KNOWLEDGE_SEARCH,
            PERM_AGENT_READ,
            PERM_REPORTS_READ,
            PERM_SETTINGS_READ,
            PERM_RULES_READ,
        }
    ),
}


def is_valid_org_role(role: str) -> bool:
    return role in ROLE_PERMISSIONS


def permissions_for_role(role: str | None) -> list[str]:
    if not role:
        return []
    return sorted(ROLE_PERMISSIONS.get(role, frozenset()))


def role_has_permission(role: str | None, permission: str) -> bool:
    if not role:
        return False
    return permission in ROLE_PERMISSIONS.get(role, frozenset())
