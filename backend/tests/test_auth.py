from __future__ import annotations

from fastapi.testclient import TestClient


def test_register_and_login(client: TestClient):
    # Register new account
    reg_res = client.post(
        "/api/auth/register",
        json={
            "email": "safety.officer@aegis.com",
            "password": "SecurePassword123",
            "full_name": "Safety Officer",
        },
    )
    assert reg_res.status_code == 201
    body = reg_res.json()
    assert "access_token" in body
    assert body["token_type"] == "bearer"
    assert body["user"]["email"] == "safety.officer@aegis.com"
    token = body["access_token"]

    # Reject duplicate email
    dup_res = client.post(
        "/api/auth/register",
        json={
            "email": "SAFETY.OFFICER@AEGIS.COM",
            "password": "AnotherPassword456",
            "full_name": "Duplicate",
        },
    )
    assert dup_res.status_code == 403
    assert "Registration is disabled" in dup_res.json()["detail"]

    # Login with valid credentials
    login_res = client.post(
        "/api/auth/login",
        json={"email": "safety.officer@aegis.com", "password": "SecurePassword123"},
    )
    assert login_res.status_code == 200
    assert "access_token" in login_res.json()

    # Login with invalid password
    bad_login = client.post(
        "/api/auth/login",
        json={"email": "safety.officer@aegis.com", "password": "WrongPassword999"},
    )
    assert bad_login.status_code == 401

    # Access /api/auth/me
    me_res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    assert me_res.json()["full_name"] == "Safety Officer"


def test_auth_me_unauthorized(client: TestClient):
    res = client.get("/api/auth/me")
    assert res.status_code == 401

    res_bad = client.get("/api/auth/me", headers={"Authorization": "Bearer invalid_token"})
    assert res_bad.status_code == 401


def test_update_profile_and_password(client: TestClient):
    reg = client.post(
        "/api/auth/register",
        json={
            "email": "worker@aegis.com",
            "password": "InitialPass123",
            "full_name": "Site Worker",
        },
    ).json()
    token = reg["access_token"]

    # Update full name
    up_name = client.put(
        "/api/auth/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"full_name": "Senior Site Worker"},
    )
    assert up_name.status_code == 200
    assert up_name.json()["full_name"] == "Senior Site Worker"

    # Fail update password with wrong current password
    bad_pw = client.put(
        "/api/auth/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"current_password": "WrongCurrent123", "new_password": "BrandNewPass789"},
    )
    assert bad_pw.status_code == 400
    assert "Current password is incorrect" in bad_pw.json()["detail"]

    # Success update password
    good_pw = client.put(
        "/api/auth/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"current_password": "InitialPass123", "new_password": "BrandNewPass789"},
    )
    assert good_pw.status_code == 200

    # Old password no longer works
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "worker@aegis.com", "password": "InitialPass123"},
        ).status_code
        == 401
    )

    # New password works
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "worker@aegis.com", "password": "BrandNewPass789"},
        ).status_code
        == 200
    )


def test_forgot_and_reset_password(client: TestClient):
    client.post(
        "/api/auth/register",
        json={
            "email": "reset.me@aegis.com",
            "password": "PasswordBeforeReset1",
            "full_name": "Reset Test",
        },
    )

    # Request reset link
    forgot = client.post("/api/auth/forgot-password", json={"email": "reset.me@aegis.com"}).json()
    assert "reset_url" in forgot
    assert forgot["reset_url"] is not None

    # Extract token from reset_url
    url = forgot["reset_url"]
    raw_token = url.split("token=")[-1]

    # Perform reset
    reset_res = client.post(
        "/api/auth/reset-password",
        json={"token": raw_token, "new_password": "PasswordAfterReset2"},
    )
    assert reset_res.status_code == 200
    assert reset_res.json()["status"] == "ok"

    # Token cannot be reused
    reuse = client.post(
        "/api/auth/reset-password",
        json={"token": raw_token, "new_password": "AnotherNewPass3"},
    )
    assert reuse.status_code == 400

    # Login with new password
    login_new = client.post(
        "/api/auth/login",
        json={"email": "reset.me@aegis.com", "password": "PasswordAfterReset2"},
    )
    assert login_new.status_code == 200
