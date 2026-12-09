"""AWS resource discovery service for EC2, S3, EBS, RDS, and Lambda."""

from datetime import datetime, timedelta, timezone
import json
import logging
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import DiscoveredResource
from app.schemas.aws import (
    EbsVolumeOut,
    Ec2InstanceOut,
    LambdaFunctionOut,
    RdsInstanceOut,
    ResourceEnvelope,
    S3BucketOut,
)
from app.services.aws_client import (
    classify_aws_error,
    clear_cache_prefix,
    get_active_region,
    get_aws_client,
    get_cached_payload,
    set_cached_payload,
    utcnow_iso,
)


logger = logging.getLogger("cloudpulse.discovery")


def _persist_resources(db: Session, resource_type: str, region: str, items: List[Dict[str, Any]]) -> None:
    """Replace cached DB snapshot for (resource_type, region) after a successful live AWS call."""
    db.query(DiscoveredResource).filter(
        DiscoveredResource.resource_type == resource_type,
        DiscoveredResource.region == region,
    ).delete(synchronize_session=False)

    now = datetime.now(timezone.utc)
    for item in items:
        res_id = str(
            item.get("instance_id")
            or item.get("bucket_name")
            or item.get("volume_id")
            or item.get("db_identifier")
            or item.get("function_name")
            or ""
        )
        name = str(item.get("name") or item.get("bucket_name") or item.get("db_identifier") or item.get("function_name") or res_id)
        state = str(item.get("state") or item.get("status") or item.get("runtime") or "active")
        db.add(
            DiscoveredResource(
                resource_type=resource_type,
                resource_id=res_id,
                name=name,
                region=str(item.get("region") or region),
                state=state,
                metadata_json=json.dumps(item, default=str),
                discovered_at=now,
            )
        )
    db.commit()


def _fetch_ec2_recent_cpu(cw_client, instance_id: str) -> tuple[Optional[float], Optional[str]]:
    """Retrieve average CPU over the last 1 hour for a single EC2 instance."""
    try:
        end = datetime.now(timezone.utc)
        start = end - timedelta(hours=1)
        resp = cw_client.get_metric_statistics(
            Namespace="AWS/EC2",
            MetricName="CPUUtilization",
            Dimensions=[{"Name": "InstanceId", "Value": instance_id}],
            StartTime=start,
            EndTime=end,
            Period=300,
            Statistics=["Average"],
        )
        points = resp.get("Datapoints", [])
        if not points:
            return None, "No CPU datapoints in last 1h"
        avg = sum(p["Average"] for p in points) / len(points)
        return round(avg, 2), None
    except Exception as exc:
        _, code, _ = classify_aws_error(exc)
        return None, f"CloudWatch CPU unavailable ({code})"


def discover_ec2(db: Session, region: Optional[str] = None, force_refresh: bool = False) -> ResourceEnvelope:
    """Discover EC2 instances in the active region."""
    target_region = region or get_active_region(db)
    cache_key = f"discovery:ec2:{target_region}"
    if not force_refresh:
        cached = get_cached_payload(db, cache_key)
        if cached:
            cached["data_origin"] = "aws_cached"
            return ResourceEnvelope(**cached)

    try:
        ec2 = get_aws_client("ec2", region=target_region)
        cw = get_aws_client("cloudwatch", region=target_region)
        paginator = ec2.get_paginator("describe_instances")
        items: List[Dict[str, Any]] = []

        for page in paginator.paginate():
            for reservation in page.get("Reservations", []):
                for inst in reservation.get("Instances", []):
                    tags = {t["Key"]: t["Value"] for t in inst.get("Tags", []) if "Key" in t and "Value" in t}
                    state = inst.get("State", {}).get("Name", "unknown")
                    instance_id = inst["InstanceId"]
                    cpu_avg = None
                    cpu_note = None
                    if state == "running":
                        cpu_avg, cpu_note = _fetch_ec2_recent_cpu(cw, instance_id)
                    else:
                        cpu_note = f"Instance state is '{state}'"

                    model = Ec2InstanceOut(
                        instance_id=instance_id,
                        name=tags.get("Name", ""),
                        instance_type=inst.get("InstanceType", "unknown"),
                        state=state,
                        availability_zone=inst.get("Placement", {}).get("AvailabilityZone", ""),
                        region=target_region,
                        launch_time=inst["LaunchTime"].isoformat() if inst.get("LaunchTime") else None,
                        public_ip=inst.get("PublicIpAddress"),
                        private_ip=inst.get("PrivateIpAddress"),
                        cpu_utilization_avg=cpu_avg,
                        cpu_note=cpu_note,
                    )
                    items.append(model.model_dump())

        _persist_resources(db, "ec2", target_region, items)
        status = "ok" if items else "empty"
        message = (
            f"Discovered {len(items)} EC2 instance(s) in {target_region}."
            if items
            else f"No EC2 instances found in {target_region}."
        )
        payload = ResourceEnvelope(
            status=status,
            data_origin="aws_live",
            region=target_region,
            retrieved_at=utcnow_iso(),
            message=message,
            count=len(items),
            items=items,
        ).model_dump()
        set_cached_payload(db, cache_key, payload, get_settings().discovery_cache_ttl_seconds)
        return ResourceEnvelope(**payload)
    except Exception as exc:
        status, code, msg = classify_aws_error(exc)
        logger.warning("EC2 discovery failed in %s (%s): %s", target_region, code, msg)
        return ResourceEnvelope(
            status=status,
            data_origin="unavailable",
            region=target_region,
            retrieved_at=utcnow_iso(),
            message=msg,
            error_code=code,
            count=0,
            items=[],
        )


def _fetch_s3_daily_metric(cw_client, bucket_name: str, metric_name: str, storage_type: str) -> Optional[int]:
    """Query S3 daily storage metrics (published once per day by AWS CloudWatch)."""
    try:
        end = datetime.now(timezone.utc)
        start = end - timedelta(days=3)
        resp = cw_client.get_metric_statistics(
            Namespace="AWS/S3",
            MetricName=metric_name,
            Dimensions=[
                {"Name": "BucketName", "Value": bucket_name},
                {"Name": "StorageType", "Value": storage_type},
            ],
            StartTime=start,
            EndTime=end,
            Period=86400,
            Statistics=["Average"],
        )
        pts = sorted(resp.get("Datapoints", []), key=lambda x: x["Timestamp"])
        if not pts:
            return None
        return int(pts[-1]["Average"])
    except Exception:
        return None


def discover_s3(db: Session, region: Optional[str] = None, force_refresh: bool = False) -> ResourceEnvelope:
    """Discover S3 buckets across the account along with region and configuration metadata."""
    target_region = region or get_active_region(db)
    cache_key = f"discovery:s3:{target_region}"
    if not force_refresh:
        cached = get_cached_payload(db, cache_key)
        if cached:
            cached["data_origin"] = "aws_cached"
            return ResourceEnvelope(**cached)

    try:
        s3 = get_aws_client("s3", region=target_region)
        resp = s3.list_buckets()
        items: List[Dict[str, Any]] = []

        for b in resp.get("Buckets", []):
            name = b["Name"]
            bucket_region = "us-east-1"
            try:
                loc = s3.get_bucket_location(Bucket=name).get("LocationConstraint")
                bucket_region = loc if loc else "us-east-1"
            except Exception:
                bucket_region = "unknown"

            versioning_status = None
            try:
                ver = s3.get_bucket_versioning(Bucket=name)
                versioning_status = ver.get("Status", "Disabled")
            except Exception:
                versioning_status = None

            encryption_enabled = None
            try:
                s3.get_bucket_encryption(Bucket=name)
                encryption_enabled = True
            except ClientError as ce:
                code = ce.response.get("Error", {}).get("Code", "")
                if code == "ServerSideEncryptionConfigurationNotFoundError":
                    encryption_enabled = False
            except Exception:
                encryption_enabled = None

            public_blocked = None
            try:
                pab = s3.get_public_access_block(Bucket=name).get("PublicAccessBlockConfiguration", {})
                public_blocked = all(
                    bool(pab.get(k, False))
                    for k in (
                        "BlockPublicAcls",
                        "IgnorePublicAcls",
                        "BlockPublicPolicy",
                        "RestrictPublicBuckets",
                    )
                )
            except ClientError as ce:
                if ce.response.get("Error", {}).get("Code") == "NoSuchPublicAccessBlockConfiguration":
                    public_blocked = False
            except Exception:
                public_blocked = None

            storage_bytes = None
            object_count = None
            storage_note = "S3 CloudWatch storage metrics update once every 24 hours."
            if bucket_region != "unknown":
                cw_bucket = get_aws_client("cloudwatch", region=bucket_region)
                storage_bytes = _fetch_s3_daily_metric(cw_bucket, name, "BucketSizeBytes", "StandardStorage")
                object_count = _fetch_s3_daily_metric(cw_bucket, name, "NumberOfObjects", "AllStorageTypes")
                if storage_bytes is None:
                    storage_note = "Daily CloudWatch storage metrics are not yet available (new/empty bucket or >24h lag)."

            model = S3BucketOut(
                bucket_name=name,
                region=bucket_region,
                creation_date=b["CreationDate"].isoformat() if b.get("CreationDate") else None,
                storage_bytes=storage_bytes,
                object_count=object_count,
                storage_note=storage_note,
                versioning_status=versioning_status,
                encryption_enabled=encryption_enabled,
                public_access_blocked=public_blocked,
            )
            items.append(model.model_dump())

        _persist_resources(db, "s3", target_region, items)
        status = "ok" if items else "empty"
        message = (
            f"Discovered {len(items)} S3 bucket(s) in the AWS account."
            if items
            else "No S3 buckets found in the AWS account."
        )
        payload = ResourceEnvelope(
            status=status,
            data_origin="aws_live",
            region=target_region,
            retrieved_at=utcnow_iso(),
            message=message,
            count=len(items),
            items=items,
        ).model_dump()
        set_cached_payload(db, cache_key, payload, get_settings().discovery_cache_ttl_seconds)
        return ResourceEnvelope(**payload)
    except Exception as exc:
        status, code, msg = classify_aws_error(exc)
        logger.warning("S3 discovery failed (%s): %s", code, msg)
        return ResourceEnvelope(
            status=status,
            data_origin="unavailable",
            region=target_region,
            retrieved_at=utcnow_iso(),
            message=msg,
            error_code=code,
            count=0,
            items=[],
        )


def discover_ebs(db: Session, region: Optional[str] = None, force_refresh: bool = False) -> ResourceEnvelope:
    """Discover EBS volumes and snapshot counts in the active region."""
    target_region = region or get_active_region(db)
    cache_key = f"discovery:ebs:{target_region}"
    if not force_refresh:
        cached = get_cached_payload(db, cache_key)
        if cached:
            cached["data_origin"] = "aws_cached"
            return ResourceEnvelope(**cached)

    try:
        ec2 = get_aws_client("ec2", region=target_region)
        snap_map: Dict[str, List[Dict[str, Any]]] = {}
        try:
            snap_paginator = ec2.get_paginator("describe_snapshots")
            for page in snap_paginator.paginate(OwnerIds=["self"]):
                for snap in page.get("Snapshots", []):
                    vid = snap.get("VolumeId", "")
                    if vid:
                        snap_map.setdefault(vid, []).append(snap)
        except Exception:
            snap_map = {}

        vol_paginator = ec2.get_paginator("describe_volumes")
        items: List[Dict[str, Any]] = []
        for page in vol_paginator.paginate():
            for vol in page.get("Volumes", []):
                vid = vol["VolumeId"]
                attachments = vol.get("Attachments", [])
                att = attachments[0] if attachments else {}
                snaps = sorted(
                    snap_map.get(vid, []),
                    key=lambda s: s.get("StartTime") or datetime.min.replace(tzinfo=timezone.utc),
                    reverse=True,
                )
                model = EbsVolumeOut(
                    volume_id=vid,
                    volume_type=vol.get("VolumeType", "unknown"),
                    size_gb=int(vol.get("Size", 0)),
                    state=vol.get("State", "unknown"),
                    availability_zone=vol.get("AvailabilityZone", ""),
                    region=target_region,
                    encrypted=bool(vol.get("Encrypted", False)),
                    attached_instance_id=att.get("InstanceId"),
                    attachment_state=att.get("State"),
                    snapshot_count=len(snaps),
                    latest_snapshot_id=snaps[0].get("SnapshotId") if snaps else None,
                )
                items.append(model.model_dump())

        _persist_resources(db, "ebs", target_region, items)
        status = "ok" if items else "empty"
        message = (
            f"Discovered {len(items)} EBS volume(s) in {target_region}."
            if items
            else f"No EBS volumes found in {target_region}."
        )
        payload = ResourceEnvelope(
            status=status,
            data_origin="aws_live",
            region=target_region,
            retrieved_at=utcnow_iso(),
            message=message,
            count=len(items),
            items=items,
        ).model_dump()
        set_cached_payload(db, cache_key, payload, get_settings().discovery_cache_ttl_seconds)
        return ResourceEnvelope(**payload)
    except Exception as exc:
        status, code, msg = classify_aws_error(exc)
        logger.warning("EBS discovery failed in %s (%s): %s", target_region, code, msg)
        return ResourceEnvelope(
            status=status,
            data_origin="unavailable",
            region=target_region,
            retrieved_at=utcnow_iso(),
            message=msg,
            error_code=code,
            count=0,
            items=[],
        )


def discover_rds(db: Session, region: Optional[str] = None, force_refresh: bool = False) -> ResourceEnvelope:
    """Discover RDS database instances in the active region."""
    target_region = region or get_active_region(db)
    cache_key = f"discovery:rds:{target_region}"
    if not force_refresh:
        cached = get_cached_payload(db, cache_key)
        if cached:
            cached["data_origin"] = "aws_cached"
            return ResourceEnvelope(**cached)

    try:
        rds = get_aws_client("rds", region=target_region)
        paginator = rds.get_paginator("describe_db_instances")
        items: List[Dict[str, Any]] = []
        for page in paginator.paginate():
            for db_inst in page.get("DBInstances", []):
                model = RdsInstanceOut(
                    db_identifier=db_inst["DBInstanceIdentifier"],
                    engine=db_inst.get("Engine", "unknown"),
                    engine_version=db_inst.get("EngineVersion"),
                    instance_class=db_inst.get("DBInstanceClass", "unknown"),
                    status=db_inst.get("DBInstanceStatus", "unknown"),
                    allocated_storage_gb=db_inst.get("AllocatedStorage"),
                    storage_type=db_inst.get("StorageType"),
                    multi_az=bool(db_inst.get("MultiAZ", False)),
                    region=target_region,
                )
                items.append(model.model_dump())

        _persist_resources(db, "rds", target_region, items)
        status = "ok" if items else "empty"
        message = (
            f"Discovered {len(items)} RDS database(s) in {target_region}."
            if items
            else f"No RDS databases found in {target_region}."
        )
        payload = ResourceEnvelope(
            status=status,
            data_origin="aws_live",
            region=target_region,
            retrieved_at=utcnow_iso(),
            message=message,
            count=len(items),
            items=items,
        ).model_dump()
        set_cached_payload(db, cache_key, payload, get_settings().discovery_cache_ttl_seconds)
        return ResourceEnvelope(**payload)
    except Exception as exc:
        status, code, msg = classify_aws_error(exc)
        logger.warning("RDS discovery failed in %s (%s): %s", target_region, code, msg)
        return ResourceEnvelope(
            status=status,
            data_origin="unavailable",
            region=target_region,
            retrieved_at=utcnow_iso(),
            message=msg,
            error_code=code,
            count=0,
            items=[],
        )


def discover_lambda(db: Session, region: Optional[str] = None, force_refresh: bool = False) -> ResourceEnvelope:
    """Discover Lambda functions in the active region."""
    target_region = region or get_active_region(db)
    cache_key = f"discovery:lambda:{target_region}"
    if not force_refresh:
        cached = get_cached_payload(db, cache_key)
        if cached:
            cached["data_origin"] = "aws_cached"
            return ResourceEnvelope(**cached)

    try:
        lam = get_aws_client("lambda", region=target_region)
        paginator = lam.get_paginator("list_functions")
        items: List[Dict[str, Any]] = []
        for page in paginator.paginate():
            for fn in page.get("Functions", []):
                model = LambdaFunctionOut(
                    function_name=fn["FunctionName"],
                    runtime=fn.get("Runtime"),
                    memory_mb=fn.get("MemorySize"),
                    timeout_seconds=fn.get("Timeout"),
                    last_modified=fn.get("LastModified"),
                    code_size_bytes=fn.get("CodeSize"),
                    region=target_region,
                )
                items.append(model.model_dump())

        _persist_resources(db, "lambda", target_region, items)
        status = "ok" if items else "empty"
        message = (
            f"Discovered {len(items)} Lambda function(s) in {target_region}."
            if items
            else f"No Lambda functions found in {target_region}."
        )
        payload = ResourceEnvelope(
            status=status,
            data_origin="aws_live",
            region=target_region,
            retrieved_at=utcnow_iso(),
            message=message,
            count=len(items),
            items=items,
        ).model_dump()
        set_cached_payload(db, cache_key, payload, get_settings().discovery_cache_ttl_seconds)
        return ResourceEnvelope(**payload)
    except Exception as exc:
        status, code, msg = classify_aws_error(exc)
        logger.warning("Lambda discovery failed in %s (%s): %s", target_region, code, msg)
        return ResourceEnvelope(
            status=status,
            data_origin="unavailable",
            region=target_region,
            retrieved_at=utcnow_iso(),
            message=msg,
            error_code=code,
            count=0,
            items=[],
        )


def refresh_all_resources(db: Session, region: Optional[str] = None) -> Dict[str, ResourceEnvelope]:
    """Invalidate discovery cache and run fresh discovery across all 5 resource types."""
    target_region = region or get_active_region(db)
    clear_cache_prefix(db, "discovery:")
    return {
        "ec2": discover_ec2(db, region=target_region, force_refresh=True),
        "s3": discover_s3(db, region=target_region, force_refresh=True),
        "ebs": discover_ebs(db, region=target_region, force_refresh=True),
        "rds": discover_rds(db, region=target_region, force_refresh=True),
        "lambda": discover_lambda(db, region=target_region, force_refresh=True),
    }
