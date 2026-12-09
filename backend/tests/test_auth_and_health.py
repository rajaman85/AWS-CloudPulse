"""Tests for health and authentication endpoints."""


def test_health_endpoint(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["service"] == "CloudPulse"


def test_protected_endpoint_requires_auth(client):
    resp = client.get("/api/account/settings")
    assert resp.status_code == 401


def test_login_success_and_me(client):
    login = client.post("/api/auth/login", json={"username": "testadmin", "password": "TestPass#2026"})
    assert login.status_code == 200
    token = login.json()["access_token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["username"] == "testadmin"


def test_login_invalid_password(client):
    resp = client.post("/api/auth/login", json={"username": "testadmin", "password": "wrong"})
    assert resp.status_code == 401
