"""Tests for Bill Detective AI (overview, deterministic investigation, history isolation, unavailable/demo handling)."""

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


def test_bill_detective_overview_questions_and_isolation(client: TestClient, db_session):
    headers_a, user_a = _auth_headers("alice.bill@example.com", "sub-alice-bill", db_session)
    headers_b, _ = _auth_headers("bob.bill@example.com", "sub-bob-bill", db_session)

    conn_a = AWSConnection(
        user_id=user_a.id,
        aws_account_id="444455556666",
        role_arn="arn:aws:iam::444455556666:role/CloudPulseCustomerRole",
        external_id="cp-ext-alice-bill-0001",
        region="ap-south-1",
        connection_status="connected",
        connected_at=datetime.now(timezone.utc),
    )
    db_session.add(conn_a)
    db_session.commit()
    db_session.refresh(conn_a)

    today = date.today()
    cur_start = today.replace(day=1).isoformat()
    prev_start = (today.replace(day=1) - timedelta(days=1)).replace(day=1).isoformat()

    class FakeCe:
        def get_cost_and_usage(self, **kwargs):
            grp = kwargs.get("GroupBy")
            if grp == [{"Type": "DIMENSION", "Key": "SERVICE"}] and kwargs["TimePeriod"]["Start"] == prev_start:
                return {
                    "ResultsByTime": [
                        {
                            "TimePeriod": {"Start": prev_start, "End": cur_start},
                            "Groups": [
                                {"Keys": ["Amazon Elastic Compute Cloud - Compute"], "Metrics": {"UnblendedCost": {"Amount": "12.00", "Unit": "USD"}}},
                                {"Keys": ["Amazon Simple Storage Service"], "Metrics": {"UnblendedCost": {"Amount": "4.00", "Unit": "USD"}}},
                            ],
                        },
                        {
                            "TimePeriod": {"Start": cur_start, "End": (today + timedelta(days=1)).isoformat()},
                            "Groups": [
                                {"Keys": ["Amazon Elastic Compute Cloud - Compute"], "Metrics": {"UnblendedCost": {"Amount": "28.50", "Unit": "USD"}}},
                                {"Keys": ["Amazon Simple Storage Service"], "Metrics": {"UnblendedCost": {"Amount": "4.50", "Unit": "USD"}}},
                            ],
                        },
                    ]
                }
            if grp == [{"Type": "DIMENSION", "Key": "SERVICE"}]:
                return {
                    "ResultsByTime": [
                        {
                            "TimePeriod": {"Start": prev_start, "End": (today + timedelta(days=1)).isoformat()},
                            "Groups": [
                                {"Keys": ["Amazon Elastic Compute Cloud - Compute"], "Metrics": {"UnblendedCost": {"Amount": "28.50", "Unit": "USD"}}},
                                {"Keys": ["Amazon Simple Storage Service"], "Metrics": {"UnblendedCost": {"Amount": "4.50", "Unit": "USD"}}},
                            ],
                        }
                    ]
                }
            if grp == [{"Type": "DIMENSION", "Key": "REGION"}]:
                return {
                    "ResultsByTime": [
                        {
                            "TimePeriod": {"Start": prev_start, "End": (today + timedelta(days=1)).isoformat()},
                            "Groups": [{"Keys": ["ap-south-1"], "Metrics": {"UnblendedCost": {"Amount": "33.00", "Unit": "USD"}}}],
                        }
                    ]
                }
            if kwargs["TimePeriod"]["Start"] == prev_start:
                return {
                    "ResultsByTime": [
                        {"TimePeriod": {"Start": prev_start, "End": cur_start}, "Total": {"UnblendedCost": {"Amount": "16.00", "Unit": "USD"}}},
                        {"TimePeriod": {"Start": cur_start, "End": (today + timedelta(days=1)).isoformat()}, "Total": {"UnblendedCost": {"Amount": "33.00", "Unit": "USD"}}},
                    ]
                }
            return {
                "ResultsByTime": [
                    {"TimePeriod": {"Start": cur_start, "End": (today + timedelta(days=1)).isoformat()}, "Total": {"UnblendedCost": {"Amount": "33.00", "Unit": "USD"}}}
                ]
            }

        def get_cost_forecast(self, **_kwargs):
            return {"Total": {"Amount": "45.00"}}

    fake_ctx = SimpleNamespace(user=user_a, connection=conn_a, region="ap-south-1", client=lambda svc, region_override=None: FakeCe())

    with patch("app.services.cost_explorer_service.get_customer_context", return_value=fake_ctx), patch(
        "app.services.bill_detective_service.get_customer_context", return_value=fake_ctx
    ), patch("app.services.recommendation_engine.get_customer_context", return_value=fake_ctx), patch(
        "app.services.discovery_service.get_customer_context", return_value=fake_ctx
    ):
        ov = client.get("/api/bill-detective/overview", headers=headers_a)
        assert ov.status_code == 200
        ov_data = ov.json()
        assert ov_data["data_origin"] == "aws_live"
        assert ov_data["current_month_spend_usd"] == 33.0
        assert ov_data["previous_month_spend_usd"] == 16.0
        assert ov_data["forecasted_monthly_spend_usd"] == 45.0
        assert ov_data["largest_increases"][0]["service"] == "Amazon Elastic Compute Cloud - Compute"

        q1 = client.post("/api/bill-detective/investigate", headers=headers_a, json={"question": "Why did my AWS bill increase?"})
        assert q1.status_code == 200
        d1 = q1.json()
        assert "17.00" in d1["main_finding"]
        assert "Amazon Elastic Compute Cloud - Compute" in d1["main_finding"]
        assert d1["engine_mode"] == "deterministic_rules"
        inv_id = d1["id"]
        assert inv_id is not None

        q2 = client.post("/api/bill-detective/investigate", headers=headers_a, json={"question": "Which region has the highest spending?"})
        assert q2.status_code == 200
        assert "ap-south-1" in q2.json()["main_finding"]

        q3 = client.post("/api/bill-detective/investigate", headers=headers_a, json={"question": "Am I likely to exceed my monthly budget?"})
        assert q3.status_code == 200
        assert "45.00" in q3.json()["main_finding"]

    # History belongs strictly to Alice
    hist_a = client.get("/api/bill-detective/history", headers=headers_a)
    assert hist_a.status_code == 200
    assert len(hist_a.json()) == 3

    hist_b = client.get("/api/bill-detective/history", headers=headers_b)
    assert hist_b.status_code == 200
    assert hist_b.json() == []
    assert client.delete(f"/api/bill-detective/history/{inv_id}", headers=headers_b).status_code == 403

    # Bob without AWS connection must get unavailable (never fall back to Alice or EC2 host)
    bob_ov = client.get("/api/bill-detective/overview", headers=headers_b)
    assert bob_ov.status_code == 200
    assert bob_ov.json()["data_origin"] == "unavailable"
    assert bob_ov.json()["current_month_spend_usd"] is None

    # Demo mode must work isolated and not write real history
    demo_q = client.post("/api/bill-detective/investigate", headers=headers_b, json={"question": "Which service costs me the most?", "demo": True})
    assert demo_q.status_code == 200
    assert demo_q.json()["data_origin"] == "demo"
    assert "DEMO DATA" in demo_q.json()["main_finding"]
    assert client.get("/api/bill-detective/history", headers=headers_b).json() == []
