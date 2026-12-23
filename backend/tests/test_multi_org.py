from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.orm import Session

from app.models import (
    ActivityLog,
    Organization,
    OrganizationInvitation,
    OrganizationMember,
    User,
)
from app.permissions import (
    ROLE_ORG_ADMIN,
    ROLE_SAFETY_OFFICER,
    ROLE_SUPERVISOR,
    ROLE_VIEWER,
)
from app.routers.documents import process_document_pipeline
from app.security import create_access_token, hash_password
from app.services.audit import log_activity
from app.services.rate_limit import rate_limiter
from app.services.rules import Box
from app.services.vector_store import collection_name_for_org, get_chroma_client, query_vector_store
from tests.fakes import FakeDetector


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    rate_limiter.reset()
    yield
    rate_limiter.reset()


def _png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(30, 80, 120)).save(buf, format="PNG")
    return buf.getvalue()


def _register_org(
    client: TestClient,
    company: str,
    admin_email: str,
    admin_name: str = "Admin User",
    password: str = "StrongPass123",
) -> dict:
    res = client.post(
        "/api/organizations/register",
        json={
            "company_name": company,
            "organization_email": f"info@{company.lower().replace(' ', '')}.com",
            "industry": "Manufacturing",
            "admin_full_name": admin_name,
            "admin_email": admin_email,
            "password": password,
            "confirm_password": password,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def _invite_and_accept(
    client: TestClient,
    admin_headers: dict[str, str],
    email: str,
    role: str,
    full_name: str = "Invited User",
    password: str = "InvitedPass123",
) -> dict:
    inv_res = client.post(
        "/api/organizations/invitations",
        headers=admin_headers,
        json={"email": email, "role": role},
    )
    assert inv_res.status_code == 201, inv_res.text
    inv_body = inv_res.json()
    assert inv_body["invite_url"] is not None
    raw_token = inv_body["invite_url"].split("token=")[-1]

    # Preview must be safe and not leak token hash
    prev = client.get(f"/api/organizations/invitations/preview?token={raw_token}")
    assert prev.status_code == 200
    assert prev.json()["email"] == email.lower()
    assert "token_hash" not in prev.json()

    acc = client.post(
        "/api/organizations/invitations/accept",
        json={"token": raw_token, "full_name": full_name, "password": password},
    )
    assert acc.status_code == 200, acc.text
    return acc.json()


def test_organization_registration_and_admin_creation(client: TestClient, db_session: Session):
    body = _register_org(client, "Alpha Safety Corp", "alice@alpha.com", "Alice Admin")
    assert body["token_type"] == "bearer"
    assert body["active_role"] == ROLE_ORG_ADMIN
    assert body["active_organization"]["slug"] == "alpha-safety-corp"
    assert body["user"]["is_platform_admin"] is False

    # Duplicate slug rejected
    dup_slug = client.post(
        "/api/organizations/register",
        json={
            "company_name": "Alpha Safety Corp",
            "organization_email": "other@alpha.com",
            "admin_full_name": "Bob",
            "admin_email": "bob@other.com",
            "password": "StrongPass123",
            "confirm_password": "StrongPass123",
        },
    )
    assert dup_slug.status_code == 409

    # Duplicate admin email rejected
    dup_email = client.post(
        "/api/organizations/register",
        json={
            "company_name": "Gamma Industries",
            "organization_email": "info@gamma.com",
            "admin_full_name": "Alice Two",
            "admin_email": "ALICE@alpha.com",
            "password": "StrongPass123",
            "confirm_password": "StrongPass123",
        },
    )
    assert dup_email.status_code == 409

    # Mismatched password rejected
    bad_pw = client.post(
        "/api/organizations/register",
        json={
            "company_name": "Delta Works",
            "organization_email": "info@delta.com",
            "admin_full_name": "Dan",
            "admin_email": "dan@delta.com",
            "password": "StrongPass123",
            "confirm_password": "DifferentPass456",
        },
    )
    assert bad_pw.status_code == 400

    # Verify DB records exist and no platform admin privilege was granted
    user = db_session.query(User).filter_by(email="alice@alpha.com").first()
    assert user is not None
    assert user.is_platform_admin is False
    mem = db_session.query(OrganizationMember).filter_by(user_id=user.id).first()
    assert mem is not None
    assert mem.role == ROLE_ORG_ADMIN


def test_invitation_lifecycle_token_hashing_and_multi_org_membership(
    client: TestClient, db_session: Session
):
    org_a = _register_org(client, "Alpha Plant", "admin@alpha-plant.com")
    org_b = _register_org(client, "Beta Plant", "admin@beta-plant.com")
    headers_a = {"Authorization": f"Bearer {org_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {org_b['access_token']}"}

    # Invite new user to Org A as Safety Officer
    inv_res = client.post(
        "/api/organizations/invitations",
        headers=headers_a,
        json={"email": "sam@shared.com", "role": ROLE_SAFETY_OFFICER},
    )
    assert inv_res.status_code == 201
    raw_token = inv_res.json()["invite_url"].split("token=")[-1]

    # Raw token must NOT be stored in DB
    db_inv = db_session.get(OrganizationInvitation, inv_res.json()["id"])
    assert db_inv is not None
    assert db_inv.token_hash != raw_token
    assert len(db_inv.token_hash) == 64

    # Accept invitation
    acc = client.post(
        "/api/organizations/invitations/accept",
        json={"token": raw_token, "full_name": "Sam Shared", "password": "SharedPass123"},
    )
    assert acc.status_code == 200
    assert acc.json()["active_role"] == ROLE_SAFETY_OFFICER

    # Reusing accepted token must fail
    reuse = client.post(
        "/api/organizations/invitations/accept",
        json={"token": raw_token, "full_name": "Sam Shared", "password": "SharedPass123"},
    )
    assert reuse.status_code == 400

    # Now invite the SAME existing user into Org B as Viewer
    inv_b = client.post(
        "/api/organizations/invitations",
        headers=headers_b,
        json={"email": "sam@shared.com", "role": ROLE_VIEWER},
    )
    assert inv_b.status_code == 201
    token_b = inv_b.json()["invite_url"].split("token=")[-1]

    # Accepting for an existing account without password or matching session MUST be rejected (401)
    assert (
        client.post(
            "/api/organizations/invitations/accept",
            json={"token": token_b},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/organizations/invitations/accept",
            json={"token": token_b, "password": "WrongPassword999"},
        ).status_code
        == 401
    )

    # Accepting with the existing account's valid password succeeds
    joined_b_res = client.post(
        "/api/organizations/invitations/accept",
        json={"token": token_b, "password": "SharedPass123"},
    )
    assert joined_b_res.status_code == 200, joined_b_res.text
    joined_b = joined_b_res.json()
    assert joined_b["active_organization"]["id"] == org_b["active_organization"]["id"]
    assert joined_b["active_role"] == ROLE_VIEWER

    # Verify authenticated matching user can accept an invitation without re-entering password
    org_c = _register_org(client, "Gamma Plant", "admin@gamma-plant.com")
    headers_c = {"Authorization": f"Bearer {org_c['access_token']}"}
    inv_c = client.post(
        "/api/organizations/invitations",
        headers=headers_c,
        json={"email": "sam@shared.com", "role": ROLE_SUPERVISOR},
    )
    assert inv_c.status_code == 201
    token_c = inv_c.json()["invite_url"].split("token=")[-1]
    joined_c_res = client.post(
        "/api/organizations/invitations/accept",
        headers={"Authorization": f"Bearer {joined_b['access_token']}"},
        json={"token": token_c},
    )
    assert joined_c_res.status_code == 200, joined_c_res.text
    assert joined_c_res.json()["active_role"] == ROLE_SUPERVISOR

    # Login should flag requires_org_selection=True
    login_res = client.post(
        "/api/auth/login",
        json={"email": "sam@shared.com", "password": "SharedPass123"},
    )
    assert login_res.status_code == 200
    login_body = login_res.json()
    assert login_body["requires_org_selection"] is True
    assert len(login_body["memberships"]) == 3

    # Switch between Org A and Org B legitimately
    sam_headers = {"Authorization": f"Bearer {login_body['access_token']}"}
    mems = client.get("/api/organizations/my-memberships", headers=sam_headers)
    assert mems.status_code == 200
    assert len(mems.json()) == 3

    switch_a = client.post(
        "/api/organizations/switch",
        headers=sam_headers,
        json={"organization_id": org_a["active_organization"]["id"]},
    )
    assert switch_a.status_code == 200
    assert switch_a.json()["active_role"] == ROLE_SAFETY_OFFICER

    # Expired invitation rejected
    exp_inv = client.post(
        "/api/organizations/invitations",
        headers=headers_a,
        json={"email": "expired@alpha.com", "role": ROLE_VIEWER},
    )
    exp_token = exp_inv.json()["invite_url"].split("token=")[-1]
    row = db_session.get(OrganizationInvitation, exp_inv.json()["id"])
    row.expires_at = datetime.now(timezone.utc) - timedelta(hours=2)
    db_session.commit()
    assert (
        client.post(
            "/api/organizations/invitations/accept",
            json={"token": exp_token, "full_name": "Late", "password": "LatePass123"},
        ).status_code
        == 400
    )


def test_cross_org_isolation_jobs_violations_documents_and_media(
    client: TestClient, fake_detector: FakeDetector
):
    org_a = _register_org(client, "Alpha Works", "admin@alpha-works.com")
    org_b = _register_org(client, "Beta Works", "admin@beta-works.com")
    headers_a = {"Authorization": f"Bearer {org_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {org_b['access_token']}"}
    org_a_id = org_a["active_organization"]["id"]

    # Org A creates a PPE analysis job producing a violation + evidence media
    fake_detector.boxes = [Box("person", 0.92, 5, 5, 50, 60)]
    job_res = client.post(
        "/api/jobs",
        headers=headers_a,
        files={"file": ("alpha_site.png", _png_bytes(), "image/png")},
    )
    assert job_res.status_code == 200
    job_id = job_res.json()["id"]

    a_detail = client.get(f"/api/jobs/{job_id}", headers=headers_a)
    assert a_detail.status_code == 200
    assert len(a_detail.json()["violations"]) >= 1
    violation_id = a_detail.json()["violations"][0]["id"]
    evidence_url = a_detail.json()["evidence"][0]["url"]
    assert f"/media/org_{org_a_id}/" in evidence_url

    # Org B CANNOT list or inspect Org A's job
    assert client.get("/api/jobs", headers=headers_b).json() == []
    assert client.get(f"/api/jobs/{job_id}", headers=headers_b).status_code == 404

    # Org B CANNOT list or review Org A's violation
    assert client.get("/api/violations", headers=headers_b).json() == []
    assert (
        client.patch(
            f"/api/violations/{violation_id}",
            headers=headers_b,
            json={"status": "cleared"},
        ).status_code
        == 404
    )

    # Org B CANNOT access Org A's evidence media or traverse paths
    client.cookies.clear()
    assert client.get(evidence_url).status_code == 401
    assert client.get(evidence_url, headers=headers_b).status_code == 403
    assert client.get(evidence_url, headers=headers_a).status_code == 200
    assert client.get(f"/media/org_{org_a_id}/../../app.db", headers=headers_a).status_code in (400, 404)

    # Org A uploads a confidential safety document
    secret_text = b"CONFIDENTIAL ALPHA PROTOCOL: Secret passcode token is HELIOS-ALPHA-99."
    up_a = client.post(
        "/api/documents/upload",
        headers=headers_a,
        files=[("files", ("alpha_secret.txt", secret_text, "text/plain"))],
    )
    assert up_a.status_code == 201
    doc_a_id = up_a.json()[0]["id"]
    process_document_pipeline(doc_a_id)

    # Org B CANNOT list, read, preview, reprocess, or delete Org A's document
    assert client.get("/api/documents", headers=headers_b).json() == []
    assert client.get(f"/api/documents/{doc_a_id}", headers=headers_b).status_code == 404
    assert client.get(f"/api/documents/{doc_a_id}/preview", headers=headers_b).status_code == 404
    assert client.get(f"/api/documents/{doc_a_id}/extractions", headers=headers_b).status_code == 404
    assert client.post(f"/api/documents/{doc_a_id}/reprocess", headers=headers_b).status_code == 404
    assert client.delete(f"/api/documents/{doc_a_id}", headers=headers_b).status_code == 404

    # Org B's dashboard must show zero of Org A's records
    dash_b = client.get("/api/dashboard", headers=headers_b).json()
    assert dash_b["total_jobs"] == 0
    assert dash_b["document_intelligence"]["total_documents"] == 0
    assert dash_b["potential_violations"] == 0


def test_cross_organization_rag_and_chromadb_collection_isolation(client: TestClient):
    org_a = _register_org(client, "Alpha RAG", "admin@alpha-rag.com")
    org_b = _register_org(client, "Beta RAG", "admin@beta-rag.com")
    headers_a = {"Authorization": f"Bearer {org_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {org_b['access_token']}"}
    org_a_id = org_a["active_organization"]["id"]
    org_b_id = org_b["active_organization"]["id"]

    # Upload distinct secrets to Org A and Org B
    doc_a = client.post(
        "/api/documents/upload",
        headers=headers_a,
        files=[
            (
                "files",
                (
                    "alpha_sop.txt",
                    b"Zone A in Alpha Plant requires titanium helmet and cobalt visor.",
                    "text/plain",
                ),
            )
        ],
    ).json()[0]["id"]
    doc_b = client.post(
        "/api/documents/upload",
        headers=headers_b,
        files=[
            (
                "files",
                (
                    "beta_sop.txt",
                    b"Zone A in Beta Plant requires emerald hardhat and amber vest.",
                    "text/plain",
                ),
            )
        ],
    ).json()[0]["id"]
    process_document_pipeline(doc_a)
    process_document_pipeline(doc_b)

    # Verify separate ChromaDB collections exist physically
    chroma = get_chroma_client()
    col_names = {c.name for c in chroma.list_collections()}
    assert collection_name_for_org(org_a_id) in col_names
    assert collection_name_for_org(org_b_id) in col_names
    assert collection_name_for_org(org_a_id) != collection_name_for_org(org_b_id)

    # Vector query inside Org B must NEVER return Alpha's passages
    b_hits = query_vector_store("titanium helmet cobalt visor", n_results=5, organization_id=org_b_id)
    assert all("titanium" not in h["passage"].lower() for h in b_hits)

    # Knowledge search API isolation
    search_a = client.post(
        "/api/knowledge/search",
        headers=headers_a,
        json={"query": "What helmet is required in Zone A?"},
    ).json()
    assert any("titanium" in h["passage"].lower() for h in search_a["results"])
    assert all("emerald" not in h["passage"].lower() for h in search_a["results"])

    search_b = client.post(
        "/api/knowledge/search",
        headers=headers_b,
        json={"query": "What helmet is required in Zone A?"},
    ).json()
    assert any("emerald" in h["passage"].lower() for h in search_b["results"])
    assert all("titanium" not in h["passage"].lower() for h in search_b["results"])

    # VisionDesk agent RAG isolation
    agent_b = client.post(
        "/api/agent/chat",
        headers=headers_b,
        data={"query": "What helmet is required in Zone A?"},
    )
    assert agent_b.status_code == 200
    assert "titanium" not in agent_b.json()["answer"].lower()
    assert all("alpha_sop" not in c["document_name"].lower() for c in agent_b.json()["citations"])


def test_unauthorized_org_switch_and_header_spoofing(client: TestClient):
    org_a = _register_org(client, "Alpha Secure", "admin@alpha-sec.com")
    org_b = _register_org(client, "Beta Secure", "admin@beta-sec.com")
    headers_a = {"Authorization": f"Bearer {org_a['access_token']}"}
    org_b_id = org_b["active_organization"]["id"]

    # Switching to non-member organization must return 403
    sw = client.post(
        "/api/organizations/switch",
        headers=headers_a,
        json={"organization_id": org_b_id},
    )
    assert sw.status_code == 403

    # Spoofing X-Organization-Id header must return 403
    spoof_headers = {
        "Authorization": f"Bearer {org_a['access_token']}",
        "X-Organization-Id": str(org_b_id),
    }
    assert client.get("/api/dashboard", headers=spoof_headers).status_code == 403
    assert client.get("/api/jobs", headers=spoof_headers).status_code == 403
    assert client.get("/api/documents", headers=spoof_headers).status_code == 403
    assert client.get("/api/organizations/me", headers=spoof_headers).status_code == 403


def test_rbac_viewer_supervisor_and_safety_officer_restrictions(client: TestClient):
    org = _register_org(client, "RBAC Corp", "admin@rbac-corp.com")
    admin_headers = {"Authorization": f"Bearer {org['access_token']}"}

    viewer = _invite_and_accept(client, admin_headers, "viewer@rbac-corp.com", ROLE_VIEWER)
    supervisor = _invite_and_accept(client, admin_headers, "sup@rbac-corp.com", ROLE_SUPERVISOR)
    officer = _invite_and_accept(client, admin_headers, "off@rbac-corp.com", ROLE_SAFETY_OFFICER)

    viewer_h = {"Authorization": f"Bearer {viewer['access_token']}"}
    sup_h = {"Authorization": f"Bearer {supervisor['access_token']}"}
    off_h = {"Authorization": f"Bearer {officer['access_token']}"}

    # Viewer can read dashboard/reports/jobs/documents
    assert client.get("/api/dashboard", headers=viewer_h).status_code == 200
    assert client.get("/api/jobs", headers=viewer_h).status_code == 200
    assert client.get("/api/documents", headers=viewer_h).status_code == 200
    assert client.get("/api/reports/csv", headers=viewer_h).status_code == 200

    # Viewer CANNOT mutate or upload or run analysis or invite users
    assert (
        client.post(
            "/api/jobs",
            headers=viewer_h,
            files={"file": ("v.png", _png_bytes(), "image/png")},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/documents/upload",
            headers=viewer_h,
            files=[("files", ("v.txt", b"test content", "text/plain"))],
        ).status_code
        == 403
    )
    assert (
        client.post("/api/agent/chat", headers=viewer_h, data={"query": "hello"}).status_code == 403
    )
    assert (
        client.put("/api/settings", headers=viewer_h, json={"confidence_threshold": 0.5}).status_code
        == 403
    )
    assert (
        client.post(
            "/api/organizations/invitations",
            headers=viewer_h,
            json={"email": "x@rbac-corp.com", "role": ROLE_VIEWER},
        ).status_code
        == 403
    )
    assert client.get("/api/organizations/members", headers=viewer_h).status_code == 403
    assert client.get("/api/organizations/activity-logs", headers=viewer_h).status_code == 403

    # Supervisor can read dashboard and review violations, but CANNOT upload jobs/docs or invite
    assert client.get("/api/dashboard", headers=sup_h).status_code == 200
    assert (
        client.post(
            "/api/documents/upload",
            headers=sup_h,
            files=[("files", ("s.txt", b"test", "text/plain"))],
        ).status_code
        == 403
    )
    assert client.get("/api/organizations/members", headers=sup_h).status_code == 403

    # Safety Officer can upload docs/jobs, but CANNOT manage org members or update org profile
    assert (
        client.post(
            "/api/documents/upload",
            headers=off_h,
            files=[("files", ("o.txt", b"Officer safety SOP.", "text/plain"))],
        ).status_code
        == 201
    )
    assert (
        client.patch(
            "/api/organizations/me", headers=off_h, json={"name": "Hacked"}
        ).status_code
        == 403
    )
    assert client.get("/api/organizations/members", headers=off_h).status_code == 403


def test_platform_admin_restrictions_and_suspended_org(client: TestClient, db_session: Session):
    org = _register_org(client, "Suspend Test Corp", "admin@suspend.com")
    org_headers = {"Authorization": f"Bearer {org['access_token']}"}
    org_id = org["active_organization"]["id"]

    # Regular Org Admin must NOT access platform admin endpoints
    assert client.get("/api/platform/statistics", headers=org_headers).status_code == 403
    assert client.get("/api/platform/organizations", headers=org_headers).status_code == 403
    assert (
        client.patch(
            f"/api/platform/organizations/{org_id}/status",
            headers=org_headers,
            json={"status": "suspended"},
        ).status_code
        == 403
    )

    # Create a real Platform Super Admin in DB (never via public endpoint)
    padmin = User(
        email="superadmin@platform.local",
        full_name="Platform Root",
        password_hash=hash_password("SuperAdminPass123"),
        is_active=True,
        is_platform_admin=True,
    )
    db_session.add(padmin)
    db_session.commit()
    db_session.refresh(padmin)
    p_token = create_access_token(padmin.id, padmin.email)
    p_headers = {"Authorization": f"Bearer {p_token}"}

    stats = client.get("/api/platform/statistics", headers=p_headers)
    assert stats.status_code == 200
    assert stats.json()["total_organizations"] >= 1

    # Suspend organization
    susp = client.patch(
        f"/api/platform/organizations/{org_id}/status",
        headers=p_headers,
        json={"status": "suspended"},
    )
    assert susp.status_code == 200
    assert susp.json()["status"] == "suspended"

    # Suspended organization members are immediately blocked
    assert client.get("/api/dashboard", headers=org_headers).status_code == 403
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "admin@suspend.com", "password": "StrongPass123"},
        ).status_code
        == 403
    )

    # Audit log must record suspension
    audit = (
        db_session.query(ActivityLog)
        .filter_by(organization_id=org_id, action="platform_organization_status_changed")
        .first()
    )
    assert audit is not None

    # Reactivate restores access
    react = client.patch(
        f"/api/platform/organizations/{org_id}/status",
        headers=p_headers,
        json={"status": "active"},
    )
    assert react.status_code == 200
    assert client.get("/api/dashboard", headers=org_headers).status_code == 200


def test_user_deactivation_and_last_admin_protection(client: TestClient, db_session: Session):
    org = _register_org(client, "Deact Corp", "admin@deact.com")
    admin_headers = {"Authorization": f"Bearer {org['access_token']}"}
    worker = _invite_and_accept(client, admin_headers, "worker@deact.com", ROLE_SAFETY_OFFICER)
    worker_headers = {"Authorization": f"Bearer {worker['access_token']}"}

    members = client.get("/api/organizations/members", headers=admin_headers).json()
    admin_mem = next(m for m in members if m["email"] == "admin@deact.com")
    worker_mem = next(m for m in members if m["email"] == "worker@deact.com")

    # Last active admin cannot be demoted, deactivated, or removed
    assert (
        client.patch(
            f"/api/organizations/members/{admin_mem['id']}",
            headers=admin_headers,
            json={"role": ROLE_VIEWER},
        ).status_code
        == 400
    )
    assert (
        client.patch(
            f"/api/organizations/members/{admin_mem['id']}",
            headers=admin_headers,
            json={"membership_status": "deactivated"},
        ).status_code
        == 400
    )
    assert (
        client.delete(f"/api/organizations/members/{admin_mem['id']}", headers=admin_headers).status_code
        == 400
    )

    # Admin deactivates worker -> worker immediately blocked from org endpoints
    deact = client.patch(
        f"/api/organizations/members/{worker_mem['id']}",
        headers=admin_headers,
        json={"membership_status": "deactivated"},
    )
    assert deact.status_code == 200
    assert client.get("/api/dashboard", headers=worker_headers).status_code == 403

    # Audit log redacts secrets
    log_entry = log_activity(
        db_session,
        action="secret_test",
        organization_id=org["active_organization"]["id"],
        description="Header Bearer supersecretjwt123 password=MySecretPassword token=abc123",
        commit=True,
    )
    assert log_entry is not None
    assert "supersecretjwt123" not in log_entry.description
    assert "MySecretPassword" not in log_entry.description
    assert "abc123" not in log_entry.description
    assert "[REDACTED]" in log_entry.description


def test_settings_model_path_allowlist_traversal_and_cross_org_isolation(
    client: TestClient,
    db_session: Session,
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
    fake_detector: FakeDetector,
):
    from pathlib import Path

    from app.models import AppSetting, DetectionJob
    from app.services.pipeline import process_job

    # Use an isolated temporary MODELS_DIR so production backend/models/ is never modified
    models_dir = tmp_path / "models"
    models_dir.mkdir(parents=True, exist_ok=True)
    shared_model = models_dir / "ppe.pt"
    shared_model.write_bytes(b"fake-shared-pt")
    outside_model = tmp_path / "outside.pt"
    outside_model.write_bytes(b"fake-outside-pt")
    bad_ext = models_dir / "README.md"
    bad_ext.write_text("not a model")
    nested_dir = models_dir / "misc"
    nested_dir.mkdir()
    nested_model = nested_dir / "other.pt"
    nested_model.write_bytes(b"fake-nested")

    monkeypatch.setattr("app.services.storage.MODELS_DIR", models_dir)
    monkeypatch.setattr("app.routers.settings.MODELS_DIR", models_dir)

    org_a = _register_org(client, "Model Alpha", "admin@model-alpha.com")
    org_b = _register_org(client, "Model Beta", "admin@model-beta.com")
    org_a_id = org_a["active_organization"]["id"]
    org_b_id = org_b["active_organization"]["id"]
    headers_a = {"Authorization": f"Bearer {org_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {org_b['access_token']}"}

    # Seed per-org model folders inside isolated MODELS_DIR
    org_a_dir = models_dir / f"org_{org_a_id}"
    org_a_dir.mkdir()
    org_a_model = org_a_dir / "alpha_custom.pt"
    org_a_model.write_bytes(b"fake-alpha-model")

    org_b_dir = models_dir / f"org_{org_b_id}"
    org_b_dir.mkdir()
    org_b_model = org_b_dir / "beta_custom.pt"
    org_b_model.write_bytes(b"fake-beta-model")

    # 1. Valid shared relative path
    r1 = client.put("/api/settings", headers=headers_a, json={"model_path": "ppe.pt"})
    assert r1.status_code == 200, r1.text
    assert Path(r1.json()["model_path"]).resolve() == shared_model.resolve()

    # 2. Valid shared canonical absolute path
    r2 = client.put("/api/settings", headers=headers_a, json={"model_path": str(shared_model)})
    assert r2.status_code == 200, r2.text
    assert Path(r2.json()["model_path"]).resolve() == shared_model.resolve()

    # 3. Valid own-organization model path (relative & absolute)
    r3 = client.put(
        "/api/settings",
        headers=headers_a,
        json={"model_path": f"org_{org_a_id}/alpha_custom.pt"},
    )
    assert r3.status_code == 200, r3.text
    assert Path(r3.json()["model_path"]).resolve() == org_a_model.resolve()

    r4 = client.put("/api/settings", headers=headers_b, json={"model_path": str(org_b_model)})
    assert r4.status_code == 200, r4.text
    assert Path(r4.json()["model_path"]).resolve() == org_b_model.resolve()

    # 4. Invalid paths: empty, null byte, unsupported ext, non-existent, arbitrary absolute, nested
    invalid_paths = [
        "",
        "   ",
        "ppe.pt\x00.txt",
        "README.md",
        "evil.exe",
        "weights.py",
        "nonexistent.pt",
        str(outside_model),
        "/etc/passwd",
        "C:\\Windows\\System32\\cmd.exe",
        "misc/other.pt",
    ]
    for bad in invalid_paths:
        res = client.put("/api/settings", headers=headers_a, json={"model_path": bad})
        assert res.status_code == 400, f"Expected 400 for {bad!r}, got {res.status_code}: {res.text}"

    # 5. Path traversal attempts must all be rejected with 400
    traversal_paths = [
        "../outside.pt",
        "..\\outside.pt",
        f"org_{org_a_id}/../org_{org_b_id}/beta_custom.pt",
        f"org_{org_a_id}/../../outside.pt",
        "misc/../ppe.pt",
    ]
    for trav in traversal_paths:
        res = client.put("/api/settings", headers=headers_a, json={"model_path": trav})
        assert res.status_code == 400, f"Expected 400 for traversal {trav!r}, got {res.status_code}: {res.text}"

    # 6. Cross-organization model access must be rejected with 403
    assert (
        client.put(
            "/api/settings",
            headers=headers_a,
            json={"model_path": f"org_{org_b_id}/beta_custom.pt"},
        ).status_code
        == 403
    )
    assert (
        client.put(
            "/api/settings",
            headers=headers_a,
            json={"model_path": str(org_b_model)},
        ).status_code
        == 403
    )
    assert (
        client.put(
            "/api/settings",
            headers=headers_b,
            json={"model_path": f"org_{org_a_id}/alpha_custom.pt"},
        ).status_code
        == 403
    )

    # 7. Unauthorized roles cannot change model_path even to a valid path
    viewer = _invite_and_accept(client, headers_a, "viewer@model-alpha.com", ROLE_VIEWER)
    supervisor = _invite_and_accept(client, headers_a, "sup@model-alpha.com", ROLE_SUPERVISOR)
    officer = _invite_and_accept(client, headers_a, "off@model-alpha.com", ROLE_SAFETY_OFFICER)
    for role_session in (viewer, supervisor, officer):
        role_h = {"Authorization": f"Bearer {role_session['access_token']}"}
        assert (
            client.put("/api/settings", headers=role_h, json={"model_path": "ppe.pt"}).status_code
            == 403
        )

    # 8. Pipeline defense-in-depth rejects tampered DB model_path pointing outside MODELS_DIR
    setting_a = db_session.query(AppSetting).filter_by(organization_id=org_a_id).first()
    assert setting_a is not None
    setting_a.model_path = str(outside_model)
    tampered_job = DetectionJob(
        id="job-tampered-model",
        organization_id=org_a_id,
        media_type="image",
        original_filename="test.png",
        stored_path=str(tmp_path / "missing.png"),
        status="pending",
    )
    db_session.add(tampered_job)
    db_session.commit()

    process_job("job-tampered-model", fake_detector)
    db_session.expire_all()
    failed_job = db_session.get(DetectionJob, "job-tampered-model")
    assert failed_job is not None
    assert failed_job.status == "failed"
    assert "backend/models/" in (failed_job.error_message or "")

    # 9. Audit log stores relative model name rather than absolute host path
    audit = (
        db_session.query(ActivityLog)
        .filter_by(organization_id=org_a_id, action="settings_updated")
        .order_by(ActivityLog.id.desc())
        .first()
    )
    assert audit is not None
    assert str(models_dir) not in audit.description
    assert "alpha_custom.pt" in audit.description
