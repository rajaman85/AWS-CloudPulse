"""Tests for rule-based optimization recommendation engine."""

from app.schemas.aws import ResourceEnvelope
from app.schemas.metrics import MetricPoint, MetricSeries, ResourceMetricsResponse


def test_recommendations_from_historical_metrics(client, auth_headers, monkeypatch):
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
            items=[
                {
                    "volume_id": "vol-unused",
                    "volume_type": "gp2",
                    "size_gb": 50,
                    "state": "available",
                    "attached_instance_id": None,
                    "snapshot_count": 0,
                }
            ],
        ),
    )
    empty_env = lambda *_a, **_kw: ResourceEnvelope(
        status="empty", data_origin="aws_live", region="ap-south-1", message="empty", count=0, items=[]
    )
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
                    average_value=5.4,
                    max_value=14.0,
                    datapoints=[MetricPoint(timestamp="2026-12-01T00:00:00Z", value=5.4) for _ in range(24)],
                ),
                MetricSeries(
                    metric_name="NetworkIn",
                    label="NetIn",
                    unit="Bytes",
                    stat="Sum",
                    available=True,
                    datapoints=[MetricPoint(timestamp="2026-12-01T00:00:00Z", value=10_000_000)],
                ),
            ],
        ),
    )

    resp = client.get("/api/recommendations", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["count"] == 2
    rec_types = {r["rec_key"].split(":")[0] for r in data["items"]}
    assert "ec2-downsize" in rec_types
    assert "ebs-unattached" in rec_types
    assert data["total_estimated_monthly_savings_usd"] > 0
