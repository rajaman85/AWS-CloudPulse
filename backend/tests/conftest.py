"""Pytest fixtures for CloudPulse V2 multi-tenant backend tests."""

import os
from pathlib import Path
import sys

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ["DATABASE_URL"] = f"sqlite:///{(BACKEND_DIR / 'tests' / 'test_cloudpulse_v2.db').as_posix()}"
os.environ["ADMIN_USERNAME"] = "testadmin"
os.environ["ADMIN_PASSWORD"] = "TestPass#2026"
os.environ["SECRET_KEY"] = "test-secret-key-for-unit-tests-only-12345"
os.environ["COGNITO_USER_POOL_ID"] = "ap-south-1_TestPool1"
os.environ["COGNITO_APP_CLIENT_ID"] = "test-client-id-123"
os.environ["COGNITO_APP_CLIENT_SECRET"] = "test-client-secret-xyz"

from app.db.database import Base, SessionLocal, engine  # noqa: E402
from app.db.models import User  # noqa: E402
from app.main import app, init_db_and_seed  # noqa: E402
from app.services.aws_client import clear_all_sts_cache  # noqa: E402


@pytest.fixture(autouse=True)
def reset_db():
    clear_all_sts_cache()
    Base.metadata.drop_all(bind=engine)
    init_db_and_seed()
    yield
    clear_all_sts_cache()
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def admin_headers(client: TestClient):
    resp = client.post("/api/auth/login", json={"username": "testadmin", "password": "TestPass#2026"})
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def create_cognito_test_user(db, email: str, sub: str) -> User:
    user = User(
        username=email,
        cognito_sub=sub,
        email=email,
        role="user",
        account_status="active",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
