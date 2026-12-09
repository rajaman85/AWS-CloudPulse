"""Tests for V2 tenant-scoped Cost Explorer, Budgets, CloudWatch, and Recommendations."""

from datetime import datetime, timedelta, timezone
from botocore.exceptions import ClientError

from app.db.models import AWSConnection
from app.schemas.aws import ResourceEnvelope
from app.schemas.metrics import MetricPoint, MetricSeries, ResourceMetricsResponse
from tests.conftest import create_cognito_test_user


def test_cost_explorer_and_budgets_for_connected_tenant(client, db_session, monkeypatch):
    user = create_cognito_test_user(db_session, "finops@tenant.test", "sub-finops")
    conn = AWSConnection(
        user_id=user.id,
        aws_account_id="444455556666",
        role_arn="arn:aws:iam::444455556666:role/CloudPulseCustomerRole",
        external_id="cp-ext-finops-4444",
        region="ap-south-1",
        connection_status="connected",
    )
    db_session.add(conn)
    db_session.commit()

    monkeypatch.setattr("app.api.deps.decode_any_token", lambda _t: {"sub": "sub-finops", "token_use": "access"})

    class _FakeSts:
        def assume_role(self, **_kw):
            return {
                "Credentials": {
                    "AccessKeyId": "ASIAFINOPS",
                    "SecretAccessKey": "sec",
                    "SessionToken": "tok",
                    "Expiration": datetime.now(timezone.utc) + timedelta(hours=1),
                }
            }

        def get_caller_identity(self):
            return {"Account": "444455556666"}

    class _FakeCe:
        def get_cost_and_usage(self, **kwargs):
            if kwargs.get("GroupBy"):
                key = kwargs["GroupBy"][0]["Key"]
                return {
                    "ResultsByTime": [
                        {
                            "TimePeriod": kwargs["TimePeriod"],
                            "Groups": [
                                {
                                    "Keys": ["AmazonEC2" if key == "SERVICE" else "ap-south-1"],
                                    "Metrics": {"UnblendedCost": {"Amount": "2.50", "Unit": "USD"}},
                                }
                            ],
                        }
                    ]
                }
            return {
                "ResultsByTime": [
                    {
                        "TimePeriod": kwargs["TimePeriod"],
                        "Total": {"UnblendedCost": {"Amount": "2.50", "Unit": "USD"}},
                    }
                ]
            }

    class _FakeBudgets:
        def describe_budgets(self, **_kw):
            return {
                "Budgets": [
                    {
                        "BudgetName": "Customer-Budget",
                        "BudgetType": "COST",
                        "TimeUnit": "MONTHLY",
                        "BudgetLimit": {"Amount": "10.0"},
                        "CalculatedSpend": {"ActualSpend": {"Amount": "2.5"}},
                    }
                ]
            }

        def describe_notifications_for_budget(self, **_kw):
            return {"Notifications": [{"Threshold": 80.0, "NotificationType": "ACTUAL"}]}

    monkeypatch.setattr("app.services.aws_client.get_platform_client", lambda *_a, **_kw: _FakeSts())
    monkeypatch.setattr(
        "boto3.Session.client",
        lambda _self, svc, **_kw: _FakeCe() if svc == "ce" else (_FakeBudgets() if svc == "budgets" else _FakeSts()),
    )

    hdr = {"Authorization": "Bearer any"}
    first = client.get("/api/costs/analysis?granularity=MONTHLY", headers=hdr)
    assert first.status_code == 200
    assert first.json()["data_origin"] == "aws_live"
    assert first.json()["by_service"][0]["amount"] == 2.5

    second = client.get("/api/costs/analysis?granularity=MONTHLY", headers=hdr)
    assert second.json()["data_origin"] == "aws_cached"

    budgets = client.get("/api/budgets", headers=hdr)
    assert budgets.status_code == 200
    assert budgets.json()["budgets"][0]["budget_name"] == "Customer-Budget"
    assert "alerting only" in budgets.json()["important_notice"].lower()


def test_recommendations_engine_for_tenant(client, db_session, monkeypatch):
    user = create_cognito_test_user(db_session, "recs@tenant.test", "sub-recs")
    conn = AWSConnection(
        user_id=user.id,
        aws_account_id="555566667777",
        role_arn="arn:aws:iam::555566667777:role/CloudPulseCustomerRole",
        external_id="cp-ext-recs-5555",
        region="ap-south-1",
        connection_status="connected",
    )
    db_session.add(conn)
    db_session.commit()

    monkeypatch.setattr("app.api.deps.decode_any_token", lambda _t: {"sub": "sub-recs", "token_use": "access"})

    class _FakeSts:
        def assume_role(self, **_kw):
            return {
                "Credentials": {
                    "AccessKeyId": "ASIARECS",
                    "SecretAccessKey": "sec",
                    "SessionToken": "tok",
                    "Expiration": datetime.now(timezone.utc) + timedelta(hours=1),
                }
            }

    monkeypatch.setattr("app.services.aws_client.get_platform_client", lambda *_a, **_kw: _FakeSts())
    monkeypatch.setattr(
        "app.services.recommendation_engine.discover_ec2",
        lambda *_a, **_kw: ResourceEnvelope(
            status="ok",
            data_origin="aws_live",
            region="ap-south-1",
            message="ok",
            count=1,
            items=[{"instance_id": "i-lowcpu", "instance_type": "t3.small", "state": "running"}],
        ),
    )
    monkeypatch.setattr(
        "app.services.recommendation_engine.discover_ebs",
        lambda *_a, **_kw: ResourceEnvelope(
            status="ok",
            data_origin="aws_live",
            region="ap-south-1",
            message="ok",
            count=1,
            items=[{"volume_id": "vol-unused", "volume_type": "gp2", "size_gb": 50, "state": "available", "attached_instance_id": None, "snapshot_count": 0}],
        ),
    )
    empty_env = lambda *_a, **_kw: ResourceEnvelope(status="empty", data_origin="aws_live", region="ap-south-1", message="empty", count=0, items=[])
    monkeypatch.setattr("app.services.recommendation_engine.discover_rds", empty_env)
    monkeypatch.setattr("app.services.recommendation_engine.discover_lambda", empty_env)
    monkeypatch.setattr("app.services.recommendation_engine.discover_s3", empty_env)
    monkeypatch.setattr(
        "app.services.recommendation_engine.get_resource_metrics",
        lambda *_a, **_kw: ResourceMetricsResponse(
            status="ok",
            data_origin="aws_live",
            resource_type="ec2",
            resource_id="i-lowcpu",
            region="ap-south-1",
            time_range="7d",
            message="ok",
            series=[
                MetricSeries(
                    metric_name="CPUUtilization",
                    label="CPU",
                    unit="Percent",
                    stat="Average",
                    available=True,
                    average_value=4.5,
                    max_value=11.0,
                    datapoints=[MetricPoint(timestamp="2026-12-01T00:00:00Z", value=4.5) for _ in range(24)],
                ),
            ],
        ),
    )

    resp = client.get("/api/recommendations", headers={"Authorization": "Bearer any"})
    assert resp.status_code == 200
    assert resp.json()["count"] == 2
    assert resp.json()["total_estimated_monthly_savings_usd"] > 0


def test_access_denied_never_reported_as_empty(client, db_session, monkeypatch):
    user = create_cognito_test_user(db_session, "err@tenant.test", "sub-err")
    conn = AWSConnection(
        user_id=user.id,
        aws_account_id="666677778888",
        role_arn="arn:aws:iam::666677778888:role/CloudPulseCustomerRole",
        external_id="cp-ext-err-6666",
        region="ap-south-1",
        connection_status="connected",
    )
    db_session.add(conn)
    db_session.commit()

    monkeypatch.setattr("app.api.deps.decode_any_token", lambda _t: {"sub": "sub-err", "token_use": "access"})

    class _FakeSts:
        def assume_role(self, **_kw):
            return {
                "Credentials": {
                    "AccessKeyId": "ASIAERR",
                    "SecretAccessKey": "sec",
                    "SessionToken": "tok",
                    "Expiration": datetime.now(timezone.utc) + timedelta(hours=1),
                }
            }

    class _DenyEc2:
        def get_paginator(self, _op):
            raise ClientError({"Error": {"Code": "UnauthorizedOperation", "Message": "Denied"}}, "DescribeInstances")

    monkeypatch.setattr("app.services.aws_client.get_platform_client", lambda *_a, **_kw: _FakeSts())
    monkeypatch.setattr("boto3.Session.client", lambda *_a, **_kw: _DenyEc2())

    resp = client.get("/api/resources/ec2", headers={"Authorization": "Bearer any"})
    assert resp.status_code == 200
    assert resp.json()["status"] == "unavailable"
    assert resp.json()["error_code"] == "UnauthorizedOperation"
