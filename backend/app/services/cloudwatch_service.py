"""AWS CloudWatch historical utilization monitoring service."""

from datetime import datetime, timedelta, timezone
import logging
from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.schemas.metrics import MetricPoint, MetricSeries, ResourceMetricsResponse
from app.services.aws_client import (
    classify_aws_error,
    get_active_region,
    get_aws_client,
    get_cached_payload,
    set_cached_payload,
    utcnow_iso,
)


logger = logging.getLogger("cloudpulse.cloudwatch")

TIME_RANGE_CONFIG: Dict[str, Tuple[timedelta, int]] = {
    "1h": (timedelta(hours=1), 300),
    "24h": (timedelta(hours=24), 900),
    "7d": (timedelta(days=7), 3600),
    "30d": (timedelta(days=30), 21600),
}


def _query_metric_series(
    cw_client,
    namespace: str,
    metric_name: str,
    label: str,
    unit: str,
    stat: str,
    dimensions: List[Dict[str, str]],
    start: datetime,
    end: datetime,
    period: int,
    unavailable_note: Optional[str] = None,
) -> MetricSeries:
    """Fetch a single CloudWatch metric time series cleanly."""
    try:
        resp = cw_client.get_metric_statistics(
            Namespace=namespace,
            MetricName=metric_name,
            Dimensions=dimensions,
            StartTime=start,
            EndTime=end,
            Period=period,
            Statistics=[stat],
        )
        raw_pts = sorted(resp.get("Datapoints", []), key=lambda p: p["Timestamp"])
        if not raw_pts:
            return MetricSeries(
                metric_name=metric_name,
                label=label,
                unit=unit,
                stat=stat,
                available=False,
                note=unavailable_note or f"No {metric_name} datapoints published for this window.",
                datapoints=[],
            )
        points = [
            MetricPoint(timestamp=p["Timestamp"].isoformat(), value=round(float(p[stat]), 4))
            for p in raw_pts
            if stat in p
        ]
        vals = [pt.value for pt in points if pt.value is not None]
        return MetricSeries(
            metric_name=metric_name,
            label=label,
            unit=unit,
            stat=stat,
            available=bool(vals),
            latest_value=vals[-1] if vals else None,
            average_value=round(sum(vals) / len(vals), 4) if vals else None,
            max_value=max(vals) if vals else None,
            datapoints=points,
        )
    except Exception as exc:
        _, code, msg = classify_aws_error(exc)
        return MetricSeries(
            metric_name=metric_name,
            label=label,
            unit=unit,
            stat=stat,
            available=False,
            note=f"Metric query failed ({code}): {msg}",
            datapoints=[],
        )


def get_resource_metrics(
    db: Session,
    resource_type: str,
    resource_id: str,
    time_range: str = "24h",
    region: Optional[str] = None,
    force_refresh: bool = False,
) -> ResourceMetricsResponse:
    """Retrieve historical CloudWatch metrics for EC2, RDS, Lambda, or S3."""
    target_region = region or get_active_region(db)
    normalized_range = time_range if time_range in TIME_RANGE_CONFIG else "24h"
    cache_key = f"cw:{resource_type}:{resource_id}:{target_region}:{normalized_range}"

    if not force_refresh:
        cached = get_cached_payload(db, cache_key)
        if cached:
            cached["data_origin"] = "aws_cached"
            return ResourceMetricsResponse(**cached)

    delta, period = TIME_RANGE_CONFIG[normalized_range]
    end = datetime.now(timezone.utc)
    start = end - delta
    limitations: List[str] = []
    series_list: List[MetricSeries] = []

    try:
        cw = get_aws_client("cloudwatch", region=target_region)

        if resource_type == "ec2":
            dims = [{"Name": "InstanceId", "Value": resource_id}]
            series_list.append(
                _query_metric_series(cw, "AWS/EC2", "CPUUtilization", "CPU Utilization", "Percent", "Average", dims, start, end, period)
            )
            series_list.append(
                _query_metric_series(cw, "AWS/EC2", "NetworkIn", "Network In", "Bytes", "Sum", dims, start, end, period)
            )
            series_list.append(
                _query_metric_series(cw, "AWS/EC2", "NetworkOut", "Network Out", "Bytes", "Sum", dims, start, end, period)
            )
            disk_read = _query_metric_series(
                cw, "AWS/EC2", "EBSReadBytes", "EBS Disk Read Bytes", "Bytes", "Sum", dims, start, end, period,
                unavailable_note="EBSReadBytes/Disk metrics unavailable or instance has minimal disk I/O.",
            )
            if not disk_read.available:
                disk_read = _query_metric_series(
                    cw, "AWS/EC2", "DiskReadBytes", "Instance Store Read Bytes", "Bytes", "Sum", dims, start, end, period,
                    unavailable_note="Disk I/O metrics unavailable (EBS/Nitro metrics may not report DiskReadBytes; OS filesystem usage requires CloudWatch Agent).",
                )
            series_list.append(disk_read)
            mem_series = _query_metric_series(
                cw,
                "CWAgent",
                "mem_used_percent",
                "Memory Utilization (CWAgent)",
                "Percent",
                "Average",
                dims,
                start,
                end,
                period,
                unavailable_note="Memory utilization is unavailable because CloudWatch Agent is not installed/configured on this instance.",
            )
            series_list.append(mem_series)
            limitations.append(
                "AWS EC2 hypervisor metrics do not include OS-level RAM or root filesystem percentage by default; CloudWatch Agent is required for memory/disk-used metrics."
            )

        elif resource_type == "rds":
            dims = [{"Name": "DBInstanceIdentifier", "Value": resource_id}]
            series_list.extend(
                [
                    _query_metric_series(cw, "AWS/RDS", "CPUUtilization", "CPU Utilization", "Percent", "Average", dims, start, end, period),
                    _query_metric_series(cw, "AWS/RDS", "DatabaseConnections", "DB Connections", "Count", "Average", dims, start, end, period),
                    _query_metric_series(cw, "AWS/RDS", "FreeStorageSpace", "Free Storage Space", "Bytes", "Average", dims, start, end, period),
                    _query_metric_series(cw, "AWS/RDS", "ReadIOPS", "Read IOPS", "Count/Second", "Average", dims, start, end, period),
                    _query_metric_series(cw, "AWS/RDS", "WriteIOPS", "Write IOPS", "Count/Second", "Average", dims, start, end, period),
                ]
            )

        elif resource_type == "lambda":
            dims = [{"Name": "FunctionName", "Value": resource_id}]
            series_list.extend(
                [
                    _query_metric_series(cw, "AWS/Lambda", "Invocations", "Invocations", "Count", "Sum", dims, start, end, period),
                    _query_metric_series(cw, "AWS/Lambda", "Duration", "Average Duration", "Milliseconds", "Average", dims, start, end, period),
                    _query_metric_series(cw, "AWS/Lambda", "Errors", "Errors", "Count", "Sum", dims, start, end, period),
                    _query_metric_series(cw, "AWS/Lambda", "Throttles", "Throttles", "Count", "Sum", dims, start, end, period),
                ]
            )

        elif resource_type == "s3":
            # S3 daily storage metrics use period=86400 and lookback >= 3 days
            s3_start = min(start, end - timedelta(days=7))
            series_list.extend(
                [
                    _query_metric_series(
                        cw,
                        "AWS/S3",
                        "BucketSizeBytes",
                        "Bucket Size (StandardStorage)",
                        "Bytes",
                        "Average",
                        [{"Name": "BucketName", "Value": resource_id}, {"Name": "StorageType", "Value": "StandardStorage"}],
                        s3_start,
                        end,
                        86400,
                        unavailable_note="S3 BucketSizeBytes is emitted once daily by AWS; new or empty buckets may have no datapoints yet.",
                    ),
                    _query_metric_series(
                        cw,
                        "AWS/S3",
                        "NumberOfObjects",
                        "Object Count (AllStorageTypes)",
                        "Count",
                        "Average",
                        [{"Name": "BucketName", "Value": resource_id}, {"Name": "StorageType", "Value": "AllStorageTypes"}],
                        s3_start,
                        end,
                        86400,
                        unavailable_note="S3 NumberOfObjects is emitted once daily by AWS.",
                    ),
                    _query_metric_series(
                        cw,
                        "AWS/S3",
                        "AllRequests",
                        "All Requests",
                        "Count",
                        "Sum",
                        [{"Name": "BucketName", "Value": resource_id}, {"Name": "FilterId", "Value": "EntireBucket"}],
                        start,
                        end,
                        max(period, 3600),
                        unavailable_note="S3 request metrics require enabling CloudWatch Request Metrics on the bucket (extra cost applies).",
                    ),
                ]
            )
            limitations.append(
                "S3 BucketSizeBytes and NumberOfObjects are reported once per day (not real-time). Request metrics (AllRequests) are only available if CloudWatch request metrics are explicitly enabled on the bucket."
            )
        else:
            return ResourceMetricsResponse(
                status="error",
                data_origin="unavailable",
                resource_type=resource_type,
                resource_id=resource_id,
                region=target_region,
                time_range=normalized_range,
                retrieved_at=utcnow_iso(),
                message=f"Unsupported resource type '{resource_type}' for CloudWatch metrics.",
                error_code="UnsupportedResourceType",
            )

        # Quick check whether AWS returned at least one valid query (or if IAM/creds blocked all)
        any_available = any(s.available for s in series_list)
        all_auth_failed = all(
            (not s.available and s.note and ("NoCredentialsError" in s.note or "AccessDenied" in s.note or "ExpiredToken" in s.note))
            for s in series_list
        )
        if all_auth_failed:
            return ResourceMetricsResponse(
                status="unavailable",
                data_origin="unavailable",
                resource_type=resource_type,
                resource_id=resource_id,
                region=target_region,
                time_range=normalized_range,
                retrieved_at=utcnow_iso(),
                message=series_list[0].note or "CloudWatch metrics unavailable.",
                error_code="CloudWatchUnavailable",
                limitations=limitations,
                series=series_list,
            )

        payload = ResourceMetricsResponse(
            status="ok" if any_available else "empty",
            data_origin="aws_live",
            resource_type=resource_type,
            resource_id=resource_id,
            region=target_region,
            time_range=normalized_range,
            retrieved_at=utcnow_iso(),
            message=(
                f"Retrieved CloudWatch metrics for {resource_type} '{resource_id}' ({normalized_range})."
                if any_available
                else f"No CloudWatch datapoints found for {resource_type} '{resource_id}' in the selected {normalized_range} window."
            ),
            limitations=limitations,
            series=series_list,
        ).model_dump()
        set_cached_payload(db, cache_key, payload, get_settings().cloudwatch_cache_ttl_seconds)
        return ResourceMetricsResponse(**payload)

    except Exception as exc:
        status, code, msg = classify_aws_error(exc)
        logger.warning("CloudWatch query failed (%s): %s", code, msg)
        return ResourceMetricsResponse(
            status=status,
            data_origin="unavailable",
            resource_type=resource_type,
            resource_id=resource_id,
            region=target_region,
            time_range=normalized_range,
            retrieved_at=utcnow_iso(),
            message=msg,
            error_code=code,
            limitations=limitations,
            series=[],
        )
