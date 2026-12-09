"""Tests for cross-account STS AssumeRole onboarding, verification, expired credentials, and disconnection."""

from datetime import datetime, timedelta, timezone
from botocore.exceptions import ClientError

from app.db.models import AuditLog, AWSConnection, ResourceCache
from app.services.aws_client import get_customer_context
from tests.conftest import create_cognito_test_user


def _mock_cognito_auth(monkeypatch, user):
    monkeypatch.setattr(
        "app.api.deps.decode_any_token",
        lambda token: {"sub": user.cognito_sub, "token_use": "access"} if token == f"tok-{user.id}" else (_ for _ in ()).throw(ValueError("bad")),
    )


def test_onboarding_success_and_account_mismatch_and_external_id_failure(client, db_session, monkeypatch):
    alice = create_cognito_test_user(db_session, "alice@example.com", "sub-alice")
    _mock_cognito_auth(monkeypatch, alice)
    hdr = {"Authorization": f"Bearer tok-{alice.id}"}

    # Start onboarding -> generates unique ExternalId
    start = client.post(
        "/api/connections/onboarding/start",
        headers=hdr,
        json={"aws_account_id": "111122223333", "region": "ap-south-1"},
    )
    assert start.status_code == 200
    body = start.json()
    conn_id = body["connection_id"]
    expected_ext_id = body["external_id"]
    assert expected_ext_id.startswith("cp-")
    assert "CloudPulseCustomerRole" in body["cloudformation_template_yaml"]

    # 1. Incorrect Account ID in Role ARN rejected
    bad_arn = client.post(
        "/api/connections/onboarding/verify",
        headers=hdr,
        json={
            "connection_id": conn_id,
            "aws_account_id": "111122223333",
            "role_arn": "arn:aws:iam::999988887777:role/CloudPulseCustomerRole",
        },
    )
    assert bad_arn.status_code == 400

    # 2. Failed AssumeRole (e.g., wrong ExternalId on customer trust policy -> AccessDenied)
    def _deny_assume(**kwargs):
        assert kwargs["ExternalId"] == expected_ext_id
        raise ClientError({"Error": {"Code": "AccessDenied", "Message": "ExternalId mismatch"}}, "AssumeRole")

    class _FailSts:
        def assume_role(self, **kwargs):
            return _deny_assume(**kwargs)

    monkeypatch.setattr("app.services.aws_client.get_platform_client", lambda *_a, **_kw: _FailSts())
    fail_verify = client.post(
        "/api/connections/onboarding/verify",
        headers=hdr,
        json={
            "connection_id": conn_id,
            "aws_account_id": "111122223333",
            "role_arn": "arn:aws:iam::111122223333:role/CloudPulseCustomerRole",
        },
    )
    assert fail_verify.status_code == 400
    conn_row = db_session.query(AWSConnection).filter(AWSConnection.id == conn_id).first()
    assert conn_row.connection_status == "failed"

    # 3. Successful AssumeRole + GetCallerIdentity match
    class _SuccessSts:
        def assume_role(self, **kwargs):
            assert kwargs["ExternalId"] == expected_ext_id
            return {
                "Credentials": {
                    "AccessKeyId": "ASIAEXAMPLEKEY1",
                    "SecretAccessKey": "secret1",
                    "SessionToken": "token1",
                    "Expiration": datetime.now(timezone.utc) + timedelta(hours=1),
                }
            }

        def get_caller_identity(self):
            return {"Account": "111122223333"}

    monkeypatch.setattr("app.services.aws_client.get_platform_client", lambda *_a, **_kw: _SuccessSts())
    monkeypatch.setattr("boto3.Session.client", lambda *_a, **_kw: _SuccessSts())

    ok_verify = client.post(
        "/api/connections/onboarding/verify",
        headers=hdr,
        json={
            "connection_id": conn_id,
            "aws_account_id": "111122223333",
            "role_arn": "arn:aws:iam::111122223333:role/CloudPulseCustomerRole",
        },
    )
    assert ok_verify.status_code == 200
    assert ok_verify.json()["connection_status"] == "connected"
    assert ok_verify.json()["aws_account_id_masked"] == "****3333"
    # Ensure ExternalId is NOT leaked in connection listing
    listed = client.get("/api/connections", headers=hdr).json()
    assert "external_id" not in listed[0]


def test_expired_credentials_refresh_and_disconnect_purges_cache(client, db_session, monkeypatch):
    alice = create_cognito_test_user(db_session, "alice2@example.com", "sub-alice-2")
    _mock_cognito_auth(monkeypatch, alice)
    hdr = {"Authorization": f"Bearer tok-{alice.id}"}

    conn = AWSConnection(
        user_id=alice.id,
        aws_account_id="111122223333",
        role_arn="arn:aws:iam::111122223333:role/CloudPulseCustomerRole",
        external_id="cp-random-ext-id-999",
        region="ap-south-1",
        connection_status="connected",
    )
    db_session.add(conn)
    db_session.commit()
    db_session.refresh(conn)

    # Seed tenant resource cache
    db_session.add(
        ResourceCache(
            user_id=alice.id,
            aws_connection_id=conn.id,
            resource_type="ec2",
            resource_id="i-alice1",
            name="alice-box",
            region="ap-south-1",
            state="running",
            resource_data="{}",
        )
    )
    db_session.commit()

    assume_calls = {"count": 0}

    class _RotatingSts:
        def assume_role(self, **kwargs):
            assume_calls["count"] += 1
            # First call returns nearly-expired credentials (expiring in 2 mins < 5 min buffer), forcing refresh on next call
            exp = (
                datetime.now(timezone.utc) + timedelta(minutes=2)
                if assume_calls["count"] == 1
                else datetime.now(timezone.utc) + timedelta(hours=1)
            )
            return {
                "Credentials": {
                    "AccessKeyId": f"ASIAKEY{assume_calls['count']}",
                    "SecretAccessKey": "sec",
                    "SessionToken": f"tok{assume_calls['count']}",
                    "Expiration": exp,
                }
            }

    monkeypatch.setattr("app.services.aws_client.get_platform_client", lambda *_a, **_kw: _RotatingSts())

    get_customer_context(db_session, alice)
    get_customer_context(db_session, alice)
    assert assume_calls["count"] == 2  # Refreshed because first credentials were within expiry buffer

    # Disconnect AWS account
    disc = client.post(f"/api/connections/{conn.id}/disconnect", headers=hdr)
    assert disc.status_code == 200
    assert disc.json()["disconnected"] is True

    # Cached resources purged, audit preserved
    assert db_session.query(ResourceCache).filter(ResourceCache.user_id == alice.id).count() == 0
    assert db_session.query(AuditLog).filter(AuditLog.user_id == alice.id, AuditLog.action == "aws_account_disconnected").count() == 1

    # Disconnected account cannot be queried & never falls back to EC2 platform role
    ec2_res = client.get("/api/resources/ec2", headers=hdr)
    assert ec2_res.status_code == 200
    assert ec2_res.json()["status"] == "unavailable"
    assert ec2_res.json()["error_code"] == "AwsConnectionRequired"
