from __future__ import annotations

import io

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.orm import Session

from app.models import DetectionJob, SafetyIncident, Violation
from app.services.rules import Box
from tests.fakes import FakeDetector


def _png_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (64, 64), color=(20, 40, 60)).save(buffer, format="PNG")
    return buffer.getvalue()


def test_health(authenticated_client: TestClient):
    response = authenticated_client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_settings_and_rules(authenticated_client: TestClient):
    response = authenticated_client.get("/api/settings")
    assert response.status_code == 200
    body = response.json()
    assert "confidence_threshold" in body
    assert body["model"]["ready"] is True
    assert "helmet" in body["model"]["class_names"]

    rules = authenticated_client.get("/api/rules").json()
    assert len(rules) >= 2
    patched = authenticated_client.patch(f"/api/rules/{rules[0]['id']}", json={"enabled": True})
    assert patched.status_code == 200


def test_reject_unsupported_upload(authenticated_client: TestClient):
    response = authenticated_client.post(
        "/api/jobs",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert response.status_code == 400
    assert "Unsupported file type" in response.json()["detail"]


def test_empty_file_rejected(authenticated_client: TestClient):
    response = authenticated_client.post("/api/jobs", files={"file": ("empty.png", b"", "image/png")})
    assert response.status_code == 400


def test_image_job_creates_potential_violation(authenticated_client: TestClient, fake_detector: FakeDetector):
    fake_detector.boxes = [Box("person", 0.91, 8, 8, 50, 60)]
    response = authenticated_client.post(
        "/api/jobs",
        files={"file": ("site.png", _png_bytes(), "image/png")},
    )
    assert response.status_code == 200
    job_id = response.json()["id"]
    detail = authenticated_client.get(f"/api/jobs/{job_id}").json()
    assert detail["status"] == "completed"
    assert detail["detection_count"] >= 1
    statuses = {item["status"] for item in detail["violations"]}
    assert "potential_violation" in statuses


def test_dashboard_uses_stored_counts(authenticated_client: TestClient, fake_detector: FakeDetector):
    empty = authenticated_client.get("/api/dashboard").json()
    fake_detector.boxes = [Box("person", 0.9, 8, 8, 50, 60)]
    authenticated_client.post("/api/jobs", files={"file": ("site.png", _png_bytes(), "image/png")})
    filled = authenticated_client.get("/api/dashboard").json()
    assert filled["total_jobs"] == empty["total_jobs"] + 1
    assert filled["total_detections"] >= empty["total_detections"] + 1
    assert filled["potential_violations"] >= 1


def test_review_confirm_and_clear(authenticated_client: TestClient, fake_detector: FakeDetector):
    fake_detector.boxes = [Box("person", 0.9, 8, 8, 50, 60)]
    job_id = authenticated_client.post("/api/jobs", files={"file": ("site.png", _png_bytes(), "image/png")}).json()["id"]
    items = authenticated_client.get("/api/violations").json()
    assert items
    target = next(item for item in items if item["job_id"] == job_id)
    confirmed = authenticated_client.patch(
        f"/api/violations/{target['id']}",
        json={"status": "confirmed_violation", "notes": "Foreman confirmed no helmet."},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "confirmed_violation"
    assert confirmed.json()["notes"] == "Foreman confirmed no helmet."


def test_reports_csv_and_pdf(authenticated_client: TestClient, fake_detector: FakeDetector):
    empty_csv = authenticated_client.get("/api/reports/csv")
    assert empty_csv.status_code == 200
    assert "violation_id" in empty_csv.text

    fake_detector.boxes = [Box("person", 0.9, 8, 8, 50, 60)]
    authenticated_client.post("/api/jobs", files={"file": ("site.png", _png_bytes(), "image/png")})
    csv_body = authenticated_client.get("/api/reports/csv").text
    assert "potential_violation" in csv_body or "needs_review" in csv_body

    pdf = authenticated_client.get("/api/reports/pdf")
    assert pdf.status_code == 200
    assert pdf.content[:4] == b"%PDF"


def test_invalid_review_status(authenticated_client: TestClient, db_session: Session):
    job = DetectionJob(
        id="job-test",
        organization_id=1,
        media_type="image",
        original_filename="a.png",
        stored_path="a.png",
        status="completed",
    )
    db_session.add(job)
    row = Violation(
        organization_id=1,
        job_id="job-test",
        rule_name="Helmet required",
        rule_key="helmet",
        status="potential_violation",
        reason="test",
    )
    db_session.add(row)
    db_session.commit()
    response = authenticated_client.patch(f"/api/violations/{row.id}", json={"status": "invented"})
    assert response.status_code == 400

def test_final_violation_status_cannot_be_changed(
    authenticated_client: TestClient,
    db_session: Session,
):
    job = DetectionJob(
        id="job-terminal-review",
        organization_id=1,
        media_type="image",
        original_filename="review.png",
        stored_path="review.png",
        status="completed",
    )
    db_session.add(job)

    confirmed_row = Violation(
        organization_id=1,
        job_id="job-terminal-review",
        rule_name="Helmet required",
        rule_key="helmet",
        status="potential_violation",
        reason="Helmet missing",
    )
    cleared_row = Violation(
        organization_id=1,
        job_id="job-terminal-review",
        rule_name="Vest required",
        rule_key="vest",
        status="potential_violation",
        reason="Vest detected after review",
    )
    db_session.add_all([confirmed_row, cleared_row])
    db_session.commit()

    confirmed = authenticated_client.patch(
        f"/api/violations/{confirmed_row.id}",
        json={"status": "confirmed_violation"},
    )
    assert confirmed.status_code == 200

    change_confirmed = authenticated_client.patch(
        f"/api/violations/{confirmed_row.id}",
        json={"status": "cleared"},
    )
    assert change_confirmed.status_code == 400

    cleared = authenticated_client.patch(
        f"/api/violations/{cleared_row.id}",
        json={"status": "cleared"},
    )
    assert cleared.status_code == 200

    change_cleared = authenticated_client.patch(
        f"/api/violations/{cleared_row.id}",
        json={"status": "confirmed_violation"},
    )
    assert change_cleared.status_code == 400

def test_dashboard_includes_incident_analytics(
    authenticated_client: TestClient,
    db_session: Session,
):
    incidents = [
        SafetyIncident(
            id="incident-test-1",
            organization_id=1,
            title="Helmet violation",
            description="Worker observed without a helmet.",
            category="PPE Non-Compliance",
            severity="high",
            status="awaiting_approval",
            assigned_supervisor="supervisor@test.local",
            notification_status="pending",
        ),
        SafetyIncident(
            id="incident-test-2",
            organization_id=1,
            title="Unsafe working area",
            description="Unsafe working area identified.",
            category="Workplace Hazard",
            severity="medium",
            status="logged",
            assigned_supervisor="supervisor@test.local",
            notification_status="sent",
        ),
        SafetyIncident(
            id="incident-test-3",
            organization_id=1,
            title="Missing safety goggles",
            description="Worker observed without safety goggles.",
            category="PPE Non-Compliance",
            severity="high",
            status="escalated",
            assigned_supervisor="supervisor@test.local",
            notification_status="failed",
        ),
    ]

    db_session.add_all(incidents)
    db_session.commit()

    response = authenticated_client.get("/api/dashboard")

    assert response.status_code == 200

    analytics = response.json()["incident_intelligence"]

    assert analytics["total_incidents"] == 3
    assert analytics["awaiting_approval_incidents"] == 1
    assert analytics["logged_incidents"] == 1

    status_counts = {
        item["status"]: item["count"]
        for item in analytics["incidents_by_status"]
    }
    assert status_counts == {
        "awaiting_approval": 1,
        "logged": 1,
        "escalated": 1,
    }

    severity_counts = {
        item["severity"]: item["count"]
        for item in analytics["incidents_by_severity"]
    }
    assert severity_counts == {"high": 2, "medium": 1}

    notification_counts = {
        item["status"]: item["count"]
        for item in analytics["notification_outcomes"]
    }
    assert notification_counts == {
        "pending": 1,
        "sent": 1,
        "failed": 1,
    }

    assert sum(
        item["count"] for item in analytics["incidents_by_category"]
    ) == 3

    assert len(analytics["incidents_by_day"]) == 7
    assert sum(
        item["incidents"] for item in analytics["incidents_by_day"]
    ) == 3