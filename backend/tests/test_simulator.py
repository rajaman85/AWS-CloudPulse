"""Tests for the What-If Cost Simulator."""


def test_simulator_ec2_downsizing_fallback_approximation(client, auth_headers, monkeypatch):
    # Ensure Pricing API falls back cleanly when offline
    monkeypatch.setattr("app.services.simulator_service._lookup_ec2_price_from_aws", lambda *_a, **_kw: None)

    resp = client.post(
        "/api/simulator/calculate",
        headers=auth_headers,
        json={
            "service": "ec2",
            "region": "ap-south-1",
            "current_instance_type": "t3.small",
            "proposed_instance_type": "t3.micro",
            "current_count": 1,
            "proposed_count": 1,
            "current_hours_per_month": 730,
            "proposed_hours_per_month": 730,
            "current_storage_gb": 20,
            "proposed_storage_gb": 20,
            "current_storage_type": "gp3",
            "proposed_storage_type": "gp3",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["pricing_source"] == "approximated_reference"
    assert data["current_estimated_monthly_usd"] > data["proposed_estimated_monthly_usd"]
    assert data["monthly_difference_usd"] > 0
    assert data["estimated_savings_pct"] > 0


def test_simulator_catalog(client, auth_headers):
    resp = client.get("/api/simulator/catalog", headers=auth_headers)
    assert resp.status_code == 200
    assert "ap-south-1" in resp.json()["regions"]
