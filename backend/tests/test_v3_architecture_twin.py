"""Tests for Architecture Cost Twin (CRUD, pricing engine, suggestions, planned-vs-actual, tenant isolation)."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.security import create_access_token
from app.db.models import AWSConnection
from tests.conftest import create_cognito_test_user


def _auth_headers(email: str, sub: str, db) -> tuple[dict, object]:
    user = create_cognito_test_user(db, email, sub)
    token = create_access_token(subject=email, role="user", user_id=user.id)
    return {"Authorization": f"Bearer {token}"}, user


def test_architecture_catalog_estimate_and_compare(client: TestClient, db_session):
    headers, _ = _auth_headers("arch1@example.com", "sub-arch-1", db_session)

    cat = client.get("/api/architectures/catalog", headers=headers)
    assert cat.status_code == 200
    service_types = {s["service_type"] for s in cat.json()["services"]}
    assert service_types == {"ec2", "s3", "rds", "lambda", "ebs", "alb", "cloudfront"}

    # Preview estimate when live pricing API is unavailable -> must use clearly labeled fallback_estimate
    with patch("app.services.architecture_service.get_platform_client", side_effect=RuntimeError("no aws creds")):
        est = client.post(
            "/api/architectures/estimate",
            headers=headers,
            json={
                "region": "ap-south-1",
                "components": [
                    {
                        "node_key": "n-ec2",
                        "service_type": "ec2",
                        "label": "Web App",
                        "region": "ap-south-1",
                        "config": {
                            "instance_type": "t3.medium",
                            "count": 1,
                            "operating_system": "Linux",
                            "hours_per_month": 730,
                            "storage_gb": 40,
                            "storage_type": "gp2",
                            "pricing_model": "On-Demand",
                        },
                    },
                    {
                        "node_key": "n-s3",
                        "service_type": "s3",
                        "label": "Assets Bucket",
                        "region": "ap-south-1",
                        "config": {"storage_gb": 200, "storage_class": "STANDARD"},
                    },
                    {
                        "node_key": "n-rds",
                        "service_type": "rds",
                        "label": "App DB",
                        "region": "ap-south-1",
                        "config": {
                            "engine": "PostgreSQL",
                            "instance_class": "db.t3.small",
                            "deployment_type": "staging",
                            "multi_az": True,
                            "storage_gb": 50,
                        },
                    },
                ],
            },
        )
    assert est.status_code == 200
    data = est.json()
    assert data["pricing_source"] == "fallback_estimate"
    assert data["total_estimated_monthly_usd"] > 0
    assert data["total_estimated_annual_usd"] == round(data["total_estimated_monthly_usd"] * 12, 2)
    assert len(data["breakdown"]) == 3
    assert len(data["suggestions"]) >= 3  # Graviton EC2, gp2->gp3, S3 IA, RDS Multi-AZ staging

    # Compare two configurations
    with patch("app.services.architecture_service.get_platform_client", side_effect=RuntimeError("no aws creds")):
        cmp_res = client.post(
            "/api/architectures/compare",
            headers=headers,
            json={
                "baseline_name": "On-Demand t3.medium",
                "baseline_components": [
                    {
                        "node_key": "a1",
                        "service_type": "ec2",
                        "label": "API",
                        "region": "ap-south-1",
                        "config": {"instance_type": "t3.medium", "count": 2, "hours_per_month": 730},
                    }
                ],
                "candidate_name": "Graviton t4g.small",
                "candidate_components": [
                    {
                        "node_key": "b1",
                        "service_type": "ec2",
                        "label": "API",
                        "region": "ap-south-1",
                        "config": {"instance_type": "t4g.small", "count": 2, "hours_per_month": 730},
                    }
                ],
            },
        )
    assert cmp_res.status_code == 200
    cmp_data = cmp_res.json()
    assert cmp_data["candidate_monthly_usd"] < cmp_data["baseline_monthly_usd"]
    assert cmp_data["monthly_difference_usd"] < 0


def test_architecture_crud_isolation_and_planned_vs_actual(client: TestClient, db_session):
    headers_a, user_a = _auth_headers("alice.twin@example.com", "sub-alice-twin", db_session)
    headers_b, _ = _auth_headers("bob.twin@example.com", "sub-bob-twin", db_session)

    conn_a = AWSConnection(
        user_id=user_a.id,
        aws_account_id="111122223333",
        role_arn="arn:aws:iam::111122223333:role/CloudPulseCustomerRole",
        external_id="cp-ext-alice-twin-0001",
        region="ap-south-1",
        connection_status="connected",
        connected_at=datetime.now(timezone.utc),
    )
    db_session.add(conn_a)
    db_session.commit()
    db_session.refresh(conn_a)

    # Create architecture project for Alice
    with patch("app.services.architecture_service.get_platform_client", side_effect=RuntimeError("offline")):
        create_res = client.post(
            "/api/architectures",
            headers=headers_a,
            json={
                "name": "Production Web Stack",
                "description": "ALB + EC2 + RDS",
                "region": "ap-south-1",
                "aws_connection_id": conn_a.id,
                "components": [
                    {"node_key": "alb-1", "service_type": "alb", "label": "Public ALB", "region": "ap-south-1", "pos_x": 60, "pos_y": 80, "config": {"count": 1, "hours_per_month": 730}},
                    {"node_key": "ec2-1", "service_type": "ec2", "label": "App Server", "region": "ap-south-1", "pos_x": 320, "pos_y": 80, "config": {"instance_type": "t3.micro", "count": 1, "hours_per_month": 730}},
                ],
                "connections": [
                    {"source_node_key": "alb-1", "target_node_key": "ec2-1", "relationship_label": "forwards_to"},
                ],
            },
        )
    assert create_res.status_code == 201
    proj_id = create_res.json()["id"]
    assert len(create_res.json()["components"]) == 2
    assert len(create_res.json()["connections"]) == 1

    # Bob cannot access or modify Alice's project
    assert client.get(f"/api/architectures/{proj_id}", headers=headers_b).status_code == 403
    assert client.put(f"/api/architectures/{proj_id}", headers=headers_b, json={"name": "Hijacked"}).status_code == 403
    assert client.delete(f"/api/architectures/{proj_id}", headers=headers_b).status_code == 403
    assert client.post(f"/api/architectures/{proj_id}/planned-vs-actual", headers=headers_b, json={}).status_code == 403

    # Alice renames and edits her project
    with patch("app.services.architecture_service.get_platform_client", side_effect=RuntimeError("offline")):
        upd = client.put(
            f"/api/architectures/{proj_id}",
            headers=headers_a,
            json={"name": "Production Web Stack v2"},
        )
    assert upd.status_code == 200
    assert upd.json()["name"] == "Production Web Stack v2"

    # Planned vs Actual using mocked Cost Explorer + Forecast via Alice's customer role
    class FakeCe:
        def get_cost_and_usage(self, **kwargs):
            if kwargs.get("GroupBy") == [{"Type": "DIMENSION", "Key": "SERVICE"}]:
                return {
                    "ResultsByTime": [
                        {
                            "TimePeriod": {"Start": "2026-12-01", "End": "2026-12-22"},
                            "Groups": [
                                {"Keys": ["Amazon Elastic Compute Cloud - Compute"], "Metrics": {"UnblendedCost": {"Amount": "14.50", "Unit": "USD"}}},
                                {"Keys": ["Elastic Load Balancing"], "Metrics": {"UnblendedCost": {"Amount": "16.20", "Unit": "USD"}}},
                            ],
                        }
                    ]
                }
            if kwargs.get("GroupBy") == [{"Type": "DIMENSION", "Key": "REGION"}]:
                return {
                    "ResultsByTime": [
                        {"TimePeriod": {"Start": "2026-12-01", "End": "2026-12-22"}, "Groups": [{"Keys": ["ap-south-1"], "Metrics": {"UnblendedCost": {"Amount": "30.70", "Unit": "USD"}}}]}
                    ]
                }
            return {"ResultsByTime": [{"TimePeriod": {"Start": "2026-12-01", "End": "2026-12-22"}, "Total": {"UnblendedCost": {"Amount": "30.70", "Unit": "USD"}}}]}

        def get_cost_forecast(self, **_kwargs):
            return {"Total": {"Amount": "42.00"}}

    fake_ctx = SimpleNamespace(
        user=user_a,
        connection=conn_a,
        region="ap-south-1",
        client=lambda svc, region_override=None: FakeCe(),
    )
    with patch("app.services.cost_explorer_service.get_customer_context", return_value=fake_ctx), patch(
        "app.services.architecture_service.get_customer_context", return_value=fake_ctx
    ), patch("app.services.architecture_service.get_platform_client", side_effect=RuntimeError("offline")):
        pva = client.post(
            f"/api/architectures/{proj_id}/planned-vs-actual",
            headers=headers_a,
            json={"billing_period_start": "2026-12-01", "billing_period_end": "2026-12-22"},
        )
    assert pva.status_code == 200
    pva_data = pva.json()
    assert pva_data["data_origin"] == "aws_live"
    assert pva_data["actual_billed_usd"] == 30.7
    assert pva_data["forecast_monthly_usd"] == 42.0
    assert len(pva_data["service_comparisons"]) >= 2

    # Demo mode remains isolated
    with patch("app.services.architecture_service.get_platform_client", side_effect=RuntimeError("offline")):
        pva_demo = client.post(
            f"/api/architectures/{proj_id}/planned-vs-actual",
            headers=headers_a,
            json={"demo": True},
        )
    assert pva_demo.status_code == 200
    assert pva_demo.json()["data_origin"] == "demo"
    assert "DEMO DATA" in pva_demo.json()["explanation"]

    # Delete project cleanly
    del_res = client.delete(f"/api/architectures/{proj_id}", headers=headers_a)
    assert del_res.status_code == 200
    assert client.get(f"/api/architectures/{proj_id}", headers=headers_a).status_code == 404
