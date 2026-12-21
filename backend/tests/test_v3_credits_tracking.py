"""Tests for AWS Promotional Credit detection and Gross-vs-Net Cost Explorer breakdown."""

from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.security import create_access_token
from app.db.models import AWSConnection
from tests.conftest import create_cognito_test_user


def test_aws_credits_covered_usage_not_hidden_as_zero(client: TestClient, db_session):
    user = create_cognito_test_user(db_session, "credits@student.test", "sub-credits-1")
    token = create_access_token(subject="credits@student.test", role="user", user_id=user.id)
    headers = {"Authorization": f"Bearer {token}"}

    conn = AWSConnection(
        user_id=user.id,
        aws_account_id="094807033027",
        role_arn="arn:aws:iam::094807033027:role/CloudPulseCustomerRole",
        external_id="cp-ext-credits-0001",
        region="ap-south-1",
        connection_status="connected",
        connected_at=datetime.now(timezone.utc),
    )
    db_session.add(conn)
    db_session.commit()
    db_session.refresh(conn)

    today = date.today()
    cur_start = today.replace(day=1).isoformat()
    prev_start = (today.replace(day=1) - timedelta(days=1)).replace(day=1).isoformat()
    tomorrow = (today + timedelta(days=1)).isoformat()

    class CreditCoveredCe:
        def get_cost_and_usage(self, **kwargs):
            grp = kwargs.get("GroupBy") or []
            flt = kwargs.get("Filter") or {}
            is_non_credit = "Not" in flt

            # RECORD_TYPE query reveals $6.24 gross usage + -$6.24 Credit = $0.00 net
            if grp == [{"Type": "DIMENSION", "Key": "RECORD_TYPE"}]:
                return {
                    "ResultsByTime": [
                        {
                            "TimePeriod": {"Start": prev_start, "End": cur_start},
                            "Groups": [{"Keys": ["Usage"], "Metrics": {"UnblendedCost": {"Amount": "0.00", "Unit": "USD"}}}],
                        },
                        {
                            "TimePeriod": {"Start": cur_start, "End": tomorrow},
                            "Groups": [
                                {"Keys": ["Usage"], "Metrics": {"UnblendedCost": {"Amount": "6.24", "Unit": "USD"}}},
                                {"Keys": ["Credit"], "Metrics": {"UnblendedCost": {"Amount": "-6.24", "Unit": "USD"}}},
                            ],
                        },
                    ]
                }

            if grp == [{"Type": "DIMENSION", "Key": "SERVICE"}]:
                if is_non_credit:
                    return {
                        "ResultsByTime": [
                            {
                                "TimePeriod": {"Start": cur_start, "End": tomorrow},
                                "Groups": [
                                    {"Keys": ["Amazon Elastic Compute Cloud - Compute"], "Metrics": {"UnblendedCost": {"Amount": "4.10", "Unit": "USD"}}},
                                    {"Keys": ["Amazon Virtual Private Cloud"], "Metrics": {"UnblendedCost": {"Amount": "1.50", "Unit": "USD"}}},
                                    {"Keys": ["AWS Cost Explorer"], "Metrics": {"UnblendedCost": {"Amount": "0.64", "Unit": "USD"}}},
                                ],
                            }
                        ]
                    }
                # Net UnblendedCost per service sums to $0.00 because Credits offset 100%
                return {
                    "ResultsByTime": [
                        {
                            "TimePeriod": {"Start": cur_start, "End": tomorrow},
                            "Groups": [
                                {"Keys": ["Amazon Elastic Compute Cloud - Compute"], "Metrics": {"UnblendedCost": {"Amount": "0.00", "Unit": "USD"}}},
                                {"Keys": ["Amazon Virtual Private Cloud"], "Metrics": {"UnblendedCost": {"Amount": "0.00", "Unit": "USD"}}},
                                {"Keys": ["AWS Cost Explorer"], "Metrics": {"UnblendedCost": {"Amount": "0.00", "Unit": "USD"}}},
                            ],
                        }
                    ]
                }

            if grp == [{"Type": "DIMENSION", "Key": "REGION"}]:
                amt = "6.24" if is_non_credit else "0.00"
                return {
                    "ResultsByTime": [
                        {
                            "TimePeriod": {"Start": cur_start, "End": tomorrow},
                            "Groups": [{"Keys": ["ap-south-1"], "Metrics": {"UnblendedCost": {"Amount": amt, "Unit": "USD"}}}],
                        }
                    ]
                }

            amt = "6.24" if is_non_credit else "0.00"
            return {
                "ResultsByTime": [
                    {"TimePeriod": {"Start": cur_start, "End": tomorrow}, "Total": {"UnblendedCost": {"Amount": amt, "Unit": "USD"}}}
                ]
            }

    fake_ctx = SimpleNamespace(user=user, connection=conn, region="ap-south-1", client=lambda *_a, **_kw: CreditCoveredCe())

    with patch("app.services.cost_explorer_service.get_customer_context", return_value=fake_ctx), patch(
        "app.services.bill_detective_service.get_customer_context", return_value=fake_ctx
    ), patch("app.services.recommendation_engine.get_customer_context", return_value=fake_ctx), patch(
        "app.services.discovery_service.get_customer_context", return_value=fake_ctx
    ):
        # 1. Cost Explorer endpoint surfaces $6.24 gross + $6.24 credits + $0.00 net
        ce_res = client.get("/api/costs/analysis?granularity=MONTHLY&force_refresh=true", headers=headers)
        assert ce_res.status_code == 200
        ce_data = ce_res.json()
        assert ce_data["gross_current_month_spend"] == 6.24
        assert ce_data["credits_applied_current_month"] == 6.24
        assert ce_data["net_current_month_spend"] == 0.0
        assert ce_data["current_month_spend"] == 6.24
        svcs = {s["service"]: s for s in ce_data["by_service"]}
        assert svcs["Amazon Elastic Compute Cloud - Compute"]["amount"] == 4.1
        assert svcs["Amazon Elastic Compute Cloud - Compute"]["credit_amount"] == 4.1
        assert svcs["Amazon Elastic Compute Cloud - Compute"]["net_amount"] == 0.0

        # 2. Bill Detective explains where credits were consumed
        bd_res = client.post(
            "/api/bill-detective/investigate",
            headers=headers,
            json={"question": "Where are my AWS credits being used?"},
        )
        assert bd_res.status_code == 200
        finding = bd_res.json()["main_finding"]
        assert "$6.24" in finding
        assert "Amazon Elastic Compute Cloud - Compute" in finding

        # 3. Budget Guardian tracks credit-covered usage against $5.00 student budget
        client.post("/api/budgets/guardian", headers=headers, json={"name": "Student $5 Cap", "monthly_limit_usd": 5.0})
        bg_res = client.get("/api/budgets/guardian", headers=headers)
        assert bg_res.status_code == 200
        b_item = bg_res.json()["budgets"][0]
        assert b_item["amount_spent_usd"] == 6.24
        assert b_item["percentage_consumed"] == 124.8
