"""Tests for strict multi-tenant isolation (IDOR prevention), no fallback, and Demo Mode isolation."""

from datetime import datetime, timedelta, timezone

from app.db.models import AWSConnection
from tests.conftest import create_cognito_test_user


def test_cross_tenant_isolation_and_demo_mode(client, db_session, monkeypatch):
    alice = create_cognito_test_user(db_session, "alice@tenant.test", "sub-alice-t")
    bob = create_cognito_test_user(db_session, "bob@tenant.test", "sub-bob-t")

    conn_a = AWSConnection(
        user_id=alice.id,
        aws_account_id="111111111111",
        role_arn="arn:aws:iam::111111111111:role/CloudPulseCustomerRole",
        external_id="cp-ext-alice-11111111",
        region="ap-south-1",
        connection_status="connected",
    )
    conn_b = AWSConnection(
        user_id=bob.id,
        aws_account_id="222222222222",
        role_arn="arn:aws:iam::222222222222:role/CloudPulseCustomerRole",
        external_id="cp-ext-bob-22222222",
        region="ap-south-1",
        connection_status="connected",
    )
    db_session.add_all([conn_a, conn_b])
    db_session.commit()
    db_session.refresh(conn_a)
    db_session.refresh(conn_b)

    monkeypatch.setattr(
        "app.api.deps.decode_any_token",
        lambda token: {"sub": token, "token_use": "access"},
    )

    # Fake STS + EC2 returning account-specific instance IDs depending on which RoleArn was assumed
    class _FakeSts:
        def assume_role(self, **kwargs):
            acct_tag = "alice" if "111111111111" in kwargs["RoleArn"] else "bob"
            return {
                "Credentials": {
                    "AccessKeyId": f"ASIA-{acct_tag}",
                    "SecretAccessKey": "sec",
                    "SessionToken": acct_tag,
                    "Expiration": datetime.now(timezone.utc) + timedelta(hours=1),
                }
            }

    class _FakePaginator:
        def __init__(self, pages):
            self._pages = pages

        def paginate(self, **_kwargs):
            return self._pages

    class _FakeEc2:
        def __init__(self, owner):
            self.owner = owner

        def get_paginator(self, _op):
            return _FakePaginator(
                [
                    {
                        "Reservations": [
                            {
                                "Instances": [
                                    {
                                        "InstanceId": f"i-{self.owner}-only",
                                        "InstanceType": "t3.micro",
                                        "State": {"Name": "running"},
                                        "Placement": {"AvailabilityZone": "ap-south-1a"},
                                        "Tags": [{"Key": "Name", "Value": f"{self.owner}-server"}],
                                    }
                                ]
                            }
                        ]
                    }
                ]
            )

    class _FakeCw:
        def get_metric_statistics(self, **_kwargs):
            return {"Datapoints": []}

    monkeypatch.setattr("app.services.aws_client.get_platform_client", lambda *_a, **_kw: _FakeSts())

    def _fake_session_client(self, service_name, **_kw):
        creds = self.get_credentials().get_frozen_credentials()
        owner = "alice" if "alice" in creds.access_key else "bob"
        if service_name == "ec2":
            return _FakeEc2(owner)
        return _FakeCw()

    monkeypatch.setattr("boto3.Session.client", _fake_session_client)

    alice_hdr = {"Authorization": "Bearer sub-alice-t"}
    bob_hdr = {"Authorization": "Bearer sub-bob-t"}

    # Alice sees only Alice's EC2 instance; Bob sees only Bob's EC2 instance
    alice_ec2 = client.get("/api/resources/ec2", headers=alice_hdr)
    assert alice_ec2.status_code == 200
    assert alice_ec2.json()["items"][0]["instance_id"] == "i-alice-only"

    bob_ec2 = client.get("/api/resources/ec2", headers=bob_hdr)
    assert bob_ec2.status_code == 200
    assert bob_ec2.json()["items"][0]["instance_id"] == "i-bob-only"

    # Cross-tenant IDOR attempt: Alice manually passes Bob's connection_id -> HTTP 403 Forbidden!
    idor_ec2 = client.get(f"/api/resources/ec2?connection_id={conn_b.id}", headers=alice_hdr)
    assert idor_ec2.status_code == 403

    idor_costs = client.get(f"/api/costs/analysis?connection_id={conn_b.id}", headers=alice_hdr)
    assert idor_costs.status_code == 403

    idor_disconnect = client.post(f"/api/connections/{conn_b.id}/disconnect", headers=alice_hdr)
    assert idor_disconnect.status_code == 403

    # Demo Mode works independently without calling Boto3 and clearly labels DEMO DATA
    charlie = create_cognito_test_user(db_session, "charlie@tenant.test", "sub-charlie-t")
    charlie_hdr = {"Authorization": "Bearer sub-charlie-t"}

    # Charlie has NO AWS connection -> must NOT fall back to EC2 platform role
    no_conn = client.get("/api/resources/ec2", headers=charlie_hdr)
    assert no_conn.status_code == 200
    assert no_conn.json()["status"] == "unavailable"
    assert no_conn.json()["error_code"] == "AwsConnectionRequired"

    no_conn_ov = client.get("/api/overview", headers=charlie_hdr)
    assert no_conn_ov.status_code == 200
    assert no_conn_ov.json()["connection"]["connected"] is False
    assert no_conn_ov.json()["connection"]["error_code"] == "AwsConnectionRequired"

    # Charlie enables Demo Mode -> receives isolated DEMO DATA
    demo_ov = client.get("/api/overview?demo=true", headers=charlie_hdr)
    assert demo_ov.status_code == 200
    assert demo_ov.json()["is_demo"] is True
    assert demo_ov.json()["counts"]["ec2_total"] == 2
    assert "DEMO" in demo_ov.json()["connection"]["account_id_masked"]
