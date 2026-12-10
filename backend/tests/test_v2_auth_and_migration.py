"""Tests for Cognito registration, login, RS256 token validation, admin preservation, and V1->V2 migration."""

from datetime import datetime, timedelta, timezone
from cryptography.hazmat.primitives.asymmetric import rsa
import jwt
from sqlalchemy import create_engine, text

from app.core.security import decode_cognito_token
from app.db.migrations import migrate_v1_to_v2


def test_health_and_unauthorized_rejection(client):
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/account/status").status_code == 401
    assert client.get("/api/connections").status_code == 401
    assert client.get("/api/admin/dashboard").status_code == 401


def test_admin_login_preserved_and_cookie_set(client):
    resp = client.post("/api/auth/login", json={"username": "testadmin", "password": "TestPass#2026"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["role"] == "admin"
    assert data["auth_provider"] == "local_admin"
    assert "cp_access_token" in resp.cookies

    # Admin dashboard accessible to admin
    adm = client.get("/api/admin/dashboard", headers={"Authorization": f"Bearer {data['access_token']}"})
    assert adm.status_code == 200
    assert adm.json()["user_stats"]["total_registered_users"] >= 1


def test_user_registration_and_verification(client, monkeypatch):
    monkeypatch.setattr(
        "app.services.cognito_service.register_user",
        lambda email, password: {"user_sub": "sub-1111-aaaa", "user_confirmed": False},
    )
    monkeypatch.setattr("app.services.cognito_service.confirm_email", lambda email, code: None)

    reg = client.post("/api/auth/register", json={"email": "alice@example.com", "password": "StrongPassword#1"})
    assert reg.status_code == 200
    assert reg.json()["verification_required"] is True

    ver = client.post("/api/auth/verify-email", json={"email": "alice@example.com", "code": "123456"})
    assert ver.status_code == 200
    assert ver.json()["verified"] is True


def test_cognito_rs256_token_validation_and_login(client, monkeypatch):
    # Generate real RSA keypair to test real PyJWT RS256 Cognito validation logic
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()

    class _FakeSigningKey:
        key = public_key

    class _FakeJwks:
        def get_signing_key_from_jwt(self, _token):
            return _FakeSigningKey()

    monkeypatch.setattr("app.core.security._get_jwks_client", lambda: _FakeJwks())

    now = datetime.now(timezone.utc)
    valid_token = jwt.encode(
        {
            "sub": "cognito-sub-alice",
            "token_use": "access",
            "client_id": "test-client-id-123",
            "iss": "https://cognito-idp.ap-south-1.amazonaws.com/ap-south-1_TestPool1",
            "exp": now + timedelta(minutes=30),
        },
        private_key,
        algorithm="RS256",
    )

    claims = decode_cognito_token(valid_token, expected_token_use="access")
    assert claims["sub"] == "cognito-sub-alice"

    # Reject wrong client_id
    bad_client_token = jwt.encode(
        {
            "sub": "cognito-sub-alice",
            "token_use": "access",
            "client_id": "wrong-client",
            "iss": "https://cognito-idp.ap-south-1.amazonaws.com/ap-south-1_TestPool1",
            "exp": now + timedelta(minutes=30),
        },
        private_key,
        algorithm="RS256",
    )
    try:
        decode_cognito_token(bad_client_token, expected_token_use="access")
        assert False, "Expected InvalidTokenError for wrong client_id"
    except jwt.InvalidTokenError:
        pass

    # Simulate Cognito password login returning RS256 access token + verify non-admin cannot access /api/admin/dashboard
    monkeypatch.setattr(
        "app.services.cognito_service.login_with_password",
        lambda email, password: {
            "mfa_required": False,
            "access_token": valid_token,
            "refresh_token": "ref-tok",
            "expires_in": 3600,
        },
    )
    monkeypatch.setattr(
        "app.services.cognito_service.get_cognito_user_profile",
        lambda _tok: {"email": "alice@example.com", "mfa_enabled": False},
    )

    login = client.post("/api/auth/login", json={"username": "alice@example.com", "password": "StrongPassword#1"})
    assert login.status_code == 200
    assert login.json()["role"] == "user"
    assert login.json()["auth_provider"] == "cognito"

    # Backend must block standard user from admin endpoint (403)
    adm_attempt = client.get("/api/admin/dashboard", headers={"Authorization": f"Bearer {valid_token}"})
    assert adm_attempt.status_code == 403


def test_v1_to_v2_migration_preserves_admin(tmp_path):
    db_file = tmp_path / "v1.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}")
    with eng.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE users (id INTEGER PRIMARY KEY, username VARCHAR(64) NOT NULL UNIQUE, password_hash VARCHAR(256) NOT NULL, role VARCHAR(32) NOT NULL, is_active BOOLEAN NOT NULL, created_at DATETIME)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO users (id, username, password_hash, role, is_active) VALUES (1, 'admin', 'pbkdf2_sha256$200000$abc$def', 'admin', 1)"
            )
        )
        conn.execute(text("CREATE TABLE discovered_resources (id INTEGER PRIMARY KEY, resource_id VARCHAR(64))"))

    migrate_v1_to_v2(eng)

    with eng.begin() as conn:
        row = conn.execute(text("SELECT id, username, role, account_status FROM users WHERE id = 1")).fetchone()
        assert row == (1, "admin", "admin", "active")
        # Verify Cognito user with NULL password_hash can now be inserted cleanly
        conn.execute(
            text(
                "INSERT INTO users (username, cognito_sub, email, password_hash, role, account_status, is_active) VALUES ('cognito@example.com', 'sub-123', 'cognito@example.com', NULL, 'user', 'active', 1)"
            )
        )
        tables = {r[0] for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).fetchall()}
        assert "aws_connections" in tables
        assert "resource_cache" in tables
        assert "discovered_resources" not in tables
