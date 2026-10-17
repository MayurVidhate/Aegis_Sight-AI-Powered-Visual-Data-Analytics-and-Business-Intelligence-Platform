from __future__ import annotations

import io

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.orm import Session

from app.models import DetectionJob, Violation
from app.services.rules import Box
from tests.fakes import FakeDetector


def _png_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (64, 64), color=(20, 40, 60)).save(buffer, format="PNG")
    return buffer.getvalue()


def test_health(client: TestClient):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_settings_and_rules(client: TestClient):
    response = client.get("/api/settings")
    assert response.status_code == 200
    body = response.json()
    assert "confidence_threshold" in body
    assert body["model"]["ready"] is True
    assert "helmet" in body["model"]["class_names"]

    rules = client.get("/api/rules").json()
    assert len(rules) >= 2
    patched = client.patch(f"/api/rules/{rules[0]['id']}", json={"enabled": True})
    assert patched.status_code == 200


def test_reject_unsupported_upload(client: TestClient):
    response = client.post(
        "/api/jobs",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert response.status_code == 400
    assert "Unsupported file type" in response.json()["detail"]


def test_empty_file_rejected(client: TestClient):
    response = client.post("/api/jobs", files={"file": ("empty.png", b"", "image/png")})
    assert response.status_code == 400


def test_image_job_creates_potential_violation(client: TestClient, fake_detector: FakeDetector):
    fake_detector.boxes = [Box("person", 0.91, 8, 8, 50, 60)]
    response = client.post(
        "/api/jobs",
        files={"file": ("site.png", _png_bytes(), "image/png")},
    )
    assert response.status_code == 200
    job_id = response.json()["id"]
    detail = client.get(f"/api/jobs/{job_id}").json()
    assert detail["status"] == "completed"
    assert detail["detection_count"] >= 1
    statuses = {item["status"] for item in detail["violations"]}
    assert "potential_violation" in statuses


def test_dashboard_uses_stored_counts(client: TestClient, fake_detector: FakeDetector):
    empty = client.get("/api/dashboard").json()
    fake_detector.boxes = [Box("person", 0.9, 8, 8, 50, 60)]
    client.post("/api/jobs", files={"file": ("site.png", _png_bytes(), "image/png")})
    filled = client.get("/api/dashboard").json()
    assert filled["total_jobs"] == empty["total_jobs"] + 1
    assert filled["total_detections"] >= empty["total_detections"] + 1
    assert filled["potential_violations"] >= 1


def test_review_confirm_and_clear(client: TestClient, fake_detector: FakeDetector):
    fake_detector.boxes = [Box("person", 0.9, 8, 8, 50, 60)]
    job_id = client.post("/api/jobs", files={"file": ("site.png", _png_bytes(), "image/png")}).json()["id"]
    items = client.get("/api/violations").json()
    assert items
    target = next(item for item in items if item["job_id"] == job_id)
    confirmed = client.patch(
        f"/api/violations/{target['id']}",
        json={"status": "confirmed_violation", "notes": "Foreman confirmed no helmet."},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "confirmed_violation"
    assert confirmed.json()["notes"] == "Foreman confirmed no helmet."


def test_reports_csv_and_pdf(client: TestClient, fake_detector: FakeDetector):
    empty_csv = client.get("/api/reports/csv")
    assert empty_csv.status_code == 200
    assert "violation_id" in empty_csv.text

    fake_detector.boxes = [Box("person", 0.9, 8, 8, 50, 60)]
    client.post("/api/jobs", files={"file": ("site.png", _png_bytes(), "image/png")})
    csv_body = client.get("/api/reports/csv").text
    assert "potential_violation" in csv_body or "needs_review" in csv_body

    pdf = client.get("/api/reports/pdf")
    assert pdf.status_code == 200
    assert pdf.content[:4] == b"%PDF"


def test_invalid_review_status(client: TestClient, db_session: Session):
    job = DetectionJob(
        id="job-test",
        media_type="image",
        original_filename="a.png",
        stored_path="a.png",
        status="completed",
    )
    db_session.add(job)
    row = Violation(
        job_id="job-test",
        rule_name="Helmet required",
        rule_key="helmet",
        status="potential_violation",
        reason="test",
    )
    db_session.add(row)
    db_session.commit()
    response = client.patch(f"/api/violations/{row.id}", json={"status": "invented"})
    assert response.status_code == 400
