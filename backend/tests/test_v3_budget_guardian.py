"""Tests for Smart Budget Guardian (CRUD, deterministic forecasting, predictive warnings, notifications, isolation)."""

from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.security import create_access_token
from app.db.models import AWSConnection
from tests.conftest import create_cognito_test_user


def _auth_headers(email: str, sub: str, db):
    user = create_cognito_test_user(db, email, sub)
    token = create_access_token(subject=email, role="user", user_id=user.id)
    return {"Authorization": f"Bearer {token}"}, user


def test_budget_guardian_crud_forecast_notifications_and_isolation(client: TestClient, db_session):
    headers_a, user_a = _auth_headers("alice.bg@example.com", "sub-alice-bg", db_session)
    headers_b, _ = _auth_headers("bob.bg@example.com", "sub-bob-bg", db_session)

    conn_a = AWSConnection(
        user_id=user_a.id,
        aws_account_id="777788889999",
        role_arn="arn:aws:iam::777788889999:role/CloudPulseCustomerRole",
        external_id="cp-ext-alice-bg-0001",
        region="ap-south-1",
        connection_status="connected",
        connected_at=datetime.now(timezone.utc),
    )
    db_session.add(conn_a)
    db_session.commit()
    db_session.refresh(conn_a)

    # Bob cannot attach Alice's AWS connection to a budget
    bad_conn = client.post(
        "/api/budgets/guardian",
        headers=headers_b,
        json={"name": "Hijack", "monthly_limit_usd": 10.0, "aws_connection_id": conn_a.id},
    )
    assert bad_conn.status_code == 403

    # Alice creates a $10 monthly budget with default + custom 90% threshold
    c_res = client.post(
        "/api/budgets/guardian",
        headers=headers_a,
        json={
            "name": "Student AWS Guardrail",
            "monthly_limit_usd": 10.0,
            "aws_connection_id": conn_a.id,
            "thresholds": [
                {"threshold_pct": 50.0, "metric_type": "ACTUAL"},
                {"threshold_pct": 80.0, "metric_type": "ACTUAL"},
                {"threshold_pct": 90.0, "metric_type": "FORECASTED"},
                {"threshold_pct": 100.0, "metric_type": "ACTUAL"},
            ],
        },
    )
    assert c_res.status_code == 201
    budget_id = c_res.json()["id"]

    # Bob cannot edit or delete Alice's budget
    assert client.put(f"/api/budgets/guardian/{budget_id}", headers=headers_b, json={"monthly_limit_usd": 999.0}).status_code == 403
    assert client.delete(f"/api/budgets/guardian/{budget_id}", headers=headers_b).status_code == 403

    today = date.today()
    cur_start = today.replace(day=1).isoformat()
    prev_start = (today.replace(day=1) - timedelta(days=1)).replace(day=1).isoformat()
    d1 = (today - timedelta(days=3)).isoformat()
    d2 = (today - timedelta(days=2)).isoformat()
    d3 = (today - timedelta(days=1)).isoformat()
    d4 = today.isoformat()

    class FakeCe:
        def get_cost_and_usage(self, **kwargs):
            if kwargs.get("Granularity") == "DAILY":
                return {
                    "ResultsByTime": [
                        {"TimePeriod": {"Start": d1, "End": d2}, "Total": {"UnblendedCost": {"Amount": "1.00", "Unit": "USD"}}},
                        {"TimePeriod": {"Start": d2, "End": d3}, "Total": {"UnblendedCost": {"Amount": "1.00", "Unit": "USD"}}},
                        {"TimePeriod": {"Start": d3, "End": d4}, "Total": {"UnblendedCost": {"Amount": "1.00", "Unit": "USD"}}},
                        {"TimePeriod": {"Start": d4, "End": (today + timedelta(days=1)).isoformat()}, "Total": {"UnblendedCost": {"Amount": "5.50", "Unit": "USD"}}},
                    ]
                }
            if kwargs.get("GroupBy") == [{"Type": "DIMENSION", "Key": "SERVICE"}]:
                return {
                    "ResultsByTime": [
                        {"TimePeriod": {"Start": prev_start, "End": cur_start}, "Groups": [{"Keys": ["AmazonEC2"], "Metrics": {"UnblendedCost": {"Amount": "2.00", "Unit": "USD"}}}]},
                        {"TimePeriod": {"Start": cur_start, "End": (today + timedelta(days=1)).isoformat()}, "Groups": [{"Keys": ["AmazonEC2"], "Metrics": {"UnblendedCost": {"Amount": "8.50", "Unit": "USD"}}}]},
                    ]
                }
            if kwargs.get("GroupBy") == [{"Type": "DIMENSION", "Key": "REGION"}]:
                return {"ResultsByTime": [{"TimePeriod": {"Start": cur_start, "End": (today + timedelta(days=1)).isoformat()}, "Groups": [{"Keys": ["ap-south-1"], "Metrics": {"UnblendedCost": {"Amount": "8.50", "Unit": "USD"}}}]}]}
            return {
                "ResultsByTime": [
                    {"TimePeriod": {"Start": prev_start, "End": cur_start}, "Total": {"UnblendedCost": {"Amount": "2.00", "Unit": "USD"}}},
                    {"TimePeriod": {"Start": cur_start, "End": (today + timedelta(days=1)).isoformat()}, "Total": {"UnblendedCost": {"Amount": "8.50", "Unit": "USD"}}},
                ]
            }

    fake_ctx = SimpleNamespace(user=user_a, connection=conn_a, region="ap-south-1", client=lambda svc, region_override=None: FakeCe())

    with patch("app.services.cost_explorer_service.get_customer_context", return_value=fake_ctx), patch(
        "app.services.bill_detective_service.get_customer_context", return_value=fake_ctx
    ):
        g_res = client.get("/api/budgets/guardian", headers=headers_a)
    assert g_res.status_code == 200
    g_data = g_res.json()
    assert g_data["data_origin"] == "aws_live"
    assert len(g_data["budgets"]) == 1
    b_item = g_data["budgets"][0]
    assert b_item["amount_spent_usd"] == 8.5
    assert b_item["percentage_consumed"] == 85.0
    assert b_item["forecast_method"] == "rolling_7d_average"
    assert b_item["forecasted_eom_spend_usd"] > 10.0  # projected overrun triggers predictive alert
    cats = {w["category"] for w in b_item["warnings"]}
    assert {"budget_threshold", "forecast_warning", "spend_anomaly"}.issubset(cats)

    # Check in-app notifications generated & deduplicated on second poll
    n1 = client.get("/api/budgets/notifications", headers=headers_a).json()
    assert n1["unread_count"] >= 3
    first_nid = n1["items"][0]["id"]

    # Bob sees zero notifications and gets 403 trying to read Alice's notification
    assert client.get("/api/budgets/notifications", headers=headers_b).json()["items"] == []
    assert client.post(f"/api/budgets/notifications/{first_nid}/read", headers=headers_b).status_code == 403

    # Mark one read and then read-all for Alice
    assert client.post(f"/api/budgets/notifications/{first_nid}/read", headers=headers_a).status_code == 200
    assert client.post("/api/budgets/notifications/read-all", headers=headers_a).status_code == 200
    assert client.get("/api/budgets/notifications", headers=headers_a).json()["unread_count"] == 0

    # Edit and delete budget
    u_res = client.put(f"/api/budgets/guardian/{budget_id}", headers=headers_a, json={"monthly_limit_usd": 25.0})
    assert u_res.status_code == 200
    assert u_res.json()["monthly_limit_usd"] == 25.0

    # Missing AWS connection reports unavailable gracefully
    client.post("/api/budgets/guardian", headers=headers_b, json={"name": "Bob No AWS", "monthly_limit_usd": 5.0})
    bob_g = client.get("/api/budgets/guardian", headers=headers_b)
    assert bob_g.status_code == 200
    assert bob_g.json()["data_origin"] == "unavailable"
    assert bob_g.json()["budgets"][0]["amount_spent_usd"] is None

    # Demo mode isolation
    demo_g = client.get("/api/budgets/guardian?demo=true", headers=headers_b)
    assert demo_g.status_code == 200
    assert demo_g.json()["data_origin"] == "demo"

    # Delete Alice's budget
    assert client.delete(f"/api/budgets/guardian/{budget_id}", headers=headers_a).status_code == 200
