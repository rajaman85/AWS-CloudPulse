"""Isolated Demo Mode sample dataset (completely separate from live AWS accounts)."""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List


def _iso_hours_ago(hours: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()


def get_demo_ec2() -> Dict[str, Any]:
    return {
        "status": "ok",
        "data_origin": "demo",
        "is_demo": True,
        "region": "ap-south-1",
        "retrieved_at": _iso_hours_ago(0),
        "message": "DEMO DATA: Sample EC2 fleet for exploration (not connected to any real AWS account).",
        "error_code": None,
        "count": 2,
        "items": [
            {
                "instance_id": "i-demo01a2b3c4d5e6f",
                "name": "demo-web-prod",
                "instance_type": "t3.medium",
                "state": "running",
                "availability_zone": "ap-south-1a",
                "region": "ap-south-1",
                "launch_time": _iso_hours_ago(420),
                "public_ip": "203.0.113.10",
                "private_ip": "10.0.1.15",
                "cpu_utilization_avg": 6.8,
                "cpu_note": "DEMO DATA (7d low-CPU candidate)",
            },
            {
                "instance_id": "i-demo09f8e7d6c5b4a",
                "name": "demo-worker-batch",
                "instance_type": "t3.small",
                "state": "running",
                "availability_zone": "ap-south-1b",
                "region": "ap-south-1",
                "launch_time": _iso_hours_ago(200),
                "public_ip": None,
                "private_ip": "10.0.2.24",
                "cpu_utilization_avg": 44.2,
                "cpu_note": "DEMO DATA",
            },
        ],
    }


def get_demo_s3() -> Dict[str, Any]:
    return {
        "status": "ok",
        "data_origin": "demo",
        "is_demo": True,
        "region": "ap-south-1",
        "retrieved_at": _iso_hours_ago(0),
        "message": "DEMO DATA: Sample S3 buckets.",
        "error_code": None,
        "count": 2,
        "items": [
            {
                "bucket_name": "demo-app-assets-ap-south-1",
                "region": "ap-south-1",
                "creation_date": _iso_hours_ago(1400),
                "storage_bytes": 18_253_611_008,
                "object_count": 4210,
                "storage_note": "DEMO DATA (simulated daily bucket storage)",
                "versioning_status": "Enabled",
                "encryption_enabled": True,
                "public_access_blocked": True,
            },
            {
                "bucket_name": "demo-analytics-archive",
                "region": "ap-south-1",
                "creation_date": _iso_hours_ago(2800),
                "storage_bytes": 85_899_345_920,
                "object_count": 19840,
                "storage_note": "DEMO DATA (lifecycle candidate)",
                "versioning_status": "Enabled",
                "encryption_enabled": True,
                "public_access_blocked": True,
            },
        ],
    }


def get_demo_ebs() -> Dict[str, Any]:
    return {
        "status": "ok",
        "data_origin": "demo",
        "is_demo": True,
        "region": "ap-south-1",
        "retrieved_at": _iso_hours_ago(0),
        "message": "DEMO DATA: Sample EBS volumes.",
        "error_code": None,
        "count": 2,
        "items": [
            {
                "volume_id": "vol-demo1111aaaa2222",
                "volume_type": "gp3",
                "size_gb": 30,
                "state": "in-use",
                "availability_zone": "ap-south-1a",
                "region": "ap-south-1",
                "encrypted": True,
                "attached_instance_id": "i-demo01a2b3c4d5e6f",
                "attachment_state": "attached",
                "snapshot_count": 2,
                "latest_snapshot_id": "snap-demo9911",
            },
            {
                "volume_id": "vol-demo3333bbbb4444",
                "volume_type": "gp2",
                "size_gb": 100,
                "state": "available",
                "availability_zone": "ap-south-1b",
                "region": "ap-south-1",
                "encrypted": True,
                "attached_instance_id": None,
                "attachment_state": None,
                "snapshot_count": 0,
                "latest_snapshot_id": None,
            },
        ],
    }


def get_demo_rds() -> Dict[str, Any]:
    return {
        "status": "ok",
        "data_origin": "demo",
        "is_demo": True,
        "region": "ap-south-1",
        "retrieved_at": _iso_hours_ago(0),
        "message": "DEMO DATA: Sample RDS database.",
        "error_code": None,
        "count": 1,
        "items": [
            {
                "db_identifier": "demo-orders-postgres",
                "engine": "postgres",
                "engine_version": "16.3",
                "instance_class": "db.t3.small",
                "status": "available",
                "allocated_storage_gb": 50,
                "storage_type": "gp3",
                "multi_az": False,
                "region": "ap-south-1",
            }
        ],
    }


def get_demo_lambda() -> Dict[str, Any]:
    return {
        "status": "ok",
        "data_origin": "demo",
        "is_demo": True,
        "region": "ap-south-1",
        "retrieved_at": _iso_hours_ago(0),
        "message": "DEMO DATA: Sample Lambda functions.",
        "error_code": None,
        "count": 1,
        "items": [
            {
                "function_name": "demo-invoice-pdf-worker",
                "runtime": "python3.12",
                "memory_mb": 512,
                "timeout_seconds": 30,
                "last_modified": _iso_hours_ago(48),
                "code_size_bytes": 1_842_120,
                "region": "ap-south-1",
            }
        ],
    }


def get_demo_costs() -> Dict[str, Any]:
    return {
        "status": "ok",
        "data_origin": "demo",
        "is_demo": True,
        "granularity": "MONTHLY",
        "start_date": "2026-07-01",
        "end_date": "2026-12-10",
        "currency": "USD",
        "cost_type_label": "DEMO DATA — Gross Usage & Sample Credits Breakdown",
        "current_month_spend": 68.40,
        "previous_month_spend": 74.15,
        "gross_current_month_spend": 68.40,
        "gross_previous_month_spend": 74.15,
        "credits_applied_current_month": 15.00,
        "credits_applied_previous_month": 15.00,
        "net_current_month_spend": 53.40,
        "net_previous_month_spend": 59.15,
        "month_over_month_delta": -5.75,
        "month_over_month_pct": -7.75,
        "total_period_spend": 412.90,
        "gross_period_spend": 412.90,
        "credits_applied_period": 90.00,
        "net_period_spend": 322.90,
        "retrieved_at": _iso_hours_ago(0),
        "message": "DEMO DATA: Sample monthly cost breakdown (not real AWS billing).",
        "error_code": None,
        "cache_note": "Demo dataset runs locally without Cost Explorer API calls.",
        "trends": [
            {"period_start": "2026-07-01", "period_end": "2026-08-01", "amount": 61.20, "currency": "USD", "cost_type": "demo"},
            {"period_start": "2026-08-01", "period_end": "2026-09-01", "amount": 64.50, "currency": "USD", "cost_type": "demo"},
            {"period_start": "2026-09-01", "period_end": "2026-10-01", "amount": 71.80, "currency": "USD", "cost_type": "demo"},
            {"period_start": "2026-10-01", "period_end": "2026-11-01", "amount": 72.85, "currency": "USD", "cost_type": "demo"},
            {"period_start": "2026-11-01", "period_end": "2026-12-01", "amount": 74.15, "currency": "USD", "cost_type": "demo"},
            {"period_start": "2026-12-01", "period_end": "2026-12-10", "amount": 68.40, "currency": "USD", "cost_type": "demo"},
        ],
        "by_service": [
            {"service": "Amazon Elastic Compute Cloud", "amount": 32.60, "currency": "USD", "percentage": 47.66, "cost_type": "demo"},
            {"service": "Amazon Relational Database Service", "amount": 21.10, "currency": "USD", "percentage": 30.85, "cost_type": "demo"},
            {"service": "Amazon Simple Storage Service", "amount": 9.80, "currency": "USD", "percentage": 14.33, "cost_type": "demo"},
            {"service": "AWS Lambda", "amount": 4.90, "currency": "USD", "percentage": 7.16, "cost_type": "demo"},
        ],
        "by_region": [
            {"region": "ap-south-1", "amount": 63.50, "currency": "USD", "percentage": 92.84, "cost_type": "demo"},
            {"region": "us-east-1", "amount": 4.90, "currency": "USD", "percentage": 7.16, "cost_type": "demo"},
        ],
    }


def get_demo_metrics(resource_type: str, resource_id: str, time_range: str) -> Dict[str, Any]:
    points_cpu: List[Dict[str, Any]] = [
        {"timestamp": _iso_hours_ago(i), "value": round(5.5 + (i % 5) * 1.4, 2)}
        for i in range(12, -1, -1)
    ]
    points_net: List[Dict[str, Any]] = [
        {"timestamp": _iso_hours_ago(i), "value": float(1_200_000 + (i % 4) * 350_000)}
        for i in range(12, -1, -1)
    ]
    return {
        "status": "ok",
        "data_origin": "demo",
        "is_demo": True,
        "resource_type": resource_type,
        "resource_id": resource_id or "i-demo01a2b3c4d5e6f",
        "region": "ap-south-1",
        "time_range": time_range,
        "retrieved_at": _iso_hours_ago(0),
        "message": f"DEMO DATA: Sample utilization series for {resource_type} ({time_range}).",
        "error_code": None,
        "limitations": ["DEMO DATA: Simulated time-series shown for preview only."],
        "series": [
            {
                "metric_name": "CPUUtilization",
                "label": "CPU Utilization (Demo)",
                "unit": "Percent",
                "stat": "Average",
                "available": True,
                "latest_value": points_cpu[-1]["value"],
                "average_value": 7.4,
                "max_value": 11.1,
                "datapoints": points_cpu,
            },
            {
                "metric_name": "NetworkIn",
                "label": "Network In (Demo)",
                "unit": "Bytes",
                "stat": "Sum",
                "available": True,
                "latest_value": points_net[-1]["value"],
                "average_value": 1650000.0,
                "max_value": 2250000.0,
                "datapoints": points_net,
            },
        ],
    }


def get_demo_recommendations() -> Dict[str, Any]:
    items = [
        {
            "rec_key": "demo-ec2-downsize:i-demo01a2b3c4d5e6f",
            "resource_id": "i-demo01a2b3c4d5e6f",
            "resource_type": "EC2",
            "reason": "DEMO DATA: Instance averaged 6.8% CPU over 7 days, indicating capacity headroom.",
            "supporting_metrics": {"cpu_avg_pct": 6.8, "cpu_max_pct": 14.2, "datapoint_count": 168},
            "observation_period": "Last 7 days (Demo Window)",
            "current_configuration": "t3.medium",
            "suggested_action": "Evaluate downsizing from t3.medium to t3.small after verifying memory usage.",
            "estimated_monthly_savings_usd": 16.35,
            "savings_note": "DEMO DATA estimate.",
            "confidence_level": "medium",
            "risk_level": "medium",
            "console_action_hint": "AWS Console -> EC2 -> Instances -> Change instance type.",
        },
        {
            "rec_key": "demo-ebs-unattached:vol-demo3333bbbb4444",
            "resource_id": "vol-demo3333bbbb4444",
            "resource_type": "EBS",
            "reason": "DEMO DATA: Unattached 100 GiB gp2 volume in 'available' state with 0 snapshots.",
            "supporting_metrics": {"state": "available", "size_gb": 100, "volume_type": "gp2", "snapshot_count": 0},
            "observation_period": "Current EBS attachment state (Demo)",
            "current_configuration": "100 GiB gp2 (unattached)",
            "suggested_action": "Create a backup snapshot if needed, then delete unused volume.",
            "estimated_monthly_savings_usd": 10.0,
            "savings_note": "DEMO DATA estimate at $0.10/GB-month.",
            "confidence_level": "high",
            "risk_level": "high",
            "console_action_hint": "AWS Console -> EC2 -> Volumes -> Create snapshot -> Delete volume.",
        },
    ]
    return {
        "status": "ok",
        "data_origin": "demo",
        "is_demo": True,
        "region": "ap-south-1",
        "retrieved_at": _iso_hours_ago(0),
        "message": "DEMO DATA: Sample optimization recommendations.",
        "error_code": None,
        "total_estimated_monthly_savings_usd": 26.35,
        "count": len(items),
        "items": items,
    }


def get_demo_budgets() -> Dict[str, Any]:
    return {
        "status": "ok",
        "data_origin": "demo",
        "is_demo": True,
        "configured_target_budget_usd": 100.0,
        "actual_month_spend_usd": 68.4,
        "retrieved_at": _iso_hours_ago(0),
        "message": "DEMO DATA: Sample AWS Budget tracking (not linked to any live AWS account).",
        "error_code": None,
        "important_notice": "AWS Budgets provide cost alerting only and do not automatically stop resources or prevent charges.",
        "budgets": [
            {
                "budget_name": "Demo-Monthly-Budget",
                "budget_type": "COST",
                "time_unit": "MONTHLY",
                "limit_amount_usd": 100.0,
                "actual_spend_usd": 68.4,
                "forecasted_spend_usd": 92.1,
                "utilization_pct": 68.4,
                "remaining_usd": 31.6,
                "alerts": [
                    {"threshold_pct": 50.0, "notification_type": "ACTUAL", "threshold_usd": 50.0, "triggered": True},
                    {"threshold_pct": 80.0, "notification_type": "ACTUAL", "threshold_usd": 80.0, "triggered": False},
                    {"threshold_pct": 100.0, "notification_type": "ACTUAL", "threshold_usd": 100.0, "triggered": False},
                ],
            }
        ],
    }


def get_demo_overview() -> Dict[str, Any]:
    costs = get_demo_costs()
    recs = get_demo_recommendations()
    return {
        "retrieved_at": _iso_hours_ago(0),
        "region": "ap-south-1",
        "is_demo": True,
        "connection": {
            "connected": False,
            "credential_source": "DEMO DATA (Isolated Sample Dataset)",
            "region": "ap-south-1",
            "account_id_masked": "DEMO",
            "caller_arn_type": "Demo Sandbox",
            "message": "Viewing isolated DEMO DATA. Connect your own AWS account to inspect real resources.",
            "error_code": None,
            "checked_at": _iso_hours_ago(0),
        },
        "counts": {
            "total_discovered": 8,
            "ec2_total": 2,
            "ec2_running": 2,
            "s3_buckets": 2,
            "ebs_volumes": 2,
            "rds_databases": 1,
            "lambda_functions": 1,
        },
        "service_statuses": {
            "ec2": {"status": "ok", "message": "DEMO DATA", "error_code": None},
            "s3": {"status": "ok", "message": "DEMO DATA", "error_code": None},
            "ebs": {"status": "ok", "message": "DEMO DATA", "error_code": None},
            "rds": {"status": "ok", "message": "DEMO DATA", "error_code": None},
            "lambda": {"status": "ok", "message": "DEMO DATA", "error_code": None},
        },
        "costs": costs,
        "utilization_snapshot": [
            {"name": "demo-web-prod", "cpu_avg": 6.8},
            {"name": "demo-worker-batch", "cpu_avg": 44.2},
        ],
        "recommendations": {
            "status": recs["status"],
            "message": recs["message"],
            "error_code": None,
            "count": recs["count"],
            "total_estimated_monthly_savings_usd": recs["total_estimated_monthly_savings_usd"],
            "recent": recs["items"],
        },
    }
