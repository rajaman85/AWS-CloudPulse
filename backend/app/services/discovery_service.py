"""Tenant-isolated AWS resource discovery service for EC2, S3, EBS, RDS, and Lambda."""

from datetime import timedelta
import json
import logging
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import ResourceCache, User
from app.schemas.aws import (
    EbsVolumeOut,
    Ec2InstanceOut,
    LambdaFunctionOut,
    RdsInstanceOut,
    ResourceEnvelope,
    S3BucketOut,
)
from app.services.aws_client import (
    ConnectionAccessDeniedError,
    classify_aws_error,
    clear_tenant_cache,
    get_cached_payload,
    get_customer_context,
    set_cached_payload,
    utcnow,
    utcnow_iso,
)


logger = logging.getLogger("cloudpulse.discovery")


def _persist_resources(
    db: Session,
    user_id: int,
    connection_id: int,
    resource_type: str,
    region: str,
    items: List[Dict[str, Any]],
) -> None:
    """Replace tenant-scoped cached snapshot for (user_id, connection_id, resource_type, region)."""
    db.query(ResourceCache).filter(
        ResourceCache.user_id == user_id,
        ResourceCache.aws_connection_id == connection_id,
        ResourceCache.resource_type == resource_type,
        ResourceCache.region == region,
    ).delete(synchronize_session=False)

    now = utcnow()
    for item in items:
        res_id = str(
            item.get("instance_id")
            or item.get("bucket_name")
            or item.get("volume_id")
            or item.get("db_identifier")
            or item.get("function_name")
            or ""
        )
        name = str(
            item.get("name")
            or item.get("bucket_name")
            or item.get("db_identifier")
            or item.get("function_name")
            or res_id
        )
        state = str(item.get("state") or item.get("status") or item.get("runtime") or "active")
        db.add(
            ResourceCache(
                user_id=user_id,
                aws_connection_id=connection_id,
                resource_type=resource_type,
                resource_id=res_id,
                name=name,
                region=str(item.get("region") or region),
                state=state,
                resource_data=json.dumps(item, default=str),
                last_updated=now,
            )
        )
    db.commit()


def _fetch_ec2_recent_cpu(cw_client, instance_id: str) -> tuple[Optional[float], Optional[str]]:
    try:
        end = utcnow()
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


def discover_ec2(
    db: Session,
    user: User,
    region: Optional[str] = None,
    connection_id: Optional[int] = None,
    force_refresh: bool = False,
) -> ResourceEnvelope:
    try:
        ctx = get_customer_context(db, user, region_override=region, connection_id=connection_id)
    except ConnectionAccessDeniedError:
        raise
    except Exception as exc:
        status, code, msg = classify_aws_error(exc)
        return ResourceEnvelope(
            status=status,
            data_origin="unavailable",
            region=region or get_settings().aws_region,
            retrieved_at=utcnow_iso(),
            message=msg,
            error_code=code,
            count=0,
            items=[],
        )

    suffix = f"discovery:ec2:{ctx.region}"
    if not force_refresh:
        cached = get_cached_payload(db, user.id, ctx.connection.id, suffix)
        if cached:
            cached["data_origin"] = "aws_cached"
            return ResourceEnvelope(**cached)

    try:
        ec2 = ctx.client("ec2")
        cw = ctx.client("cloudwatch")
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
                        region=ctx.region,
                        launch_time=inst["LaunchTime"].isoformat() if inst.get("LaunchTime") else None,
                        public_ip=inst.get("PublicIpAddress"),
                        private_ip=inst.get("PrivateIpAddress"),
                        cpu_utilization_avg=cpu_avg,
                        cpu_note=cpu_note,
                    )
                    items.append(model.model_dump())

        _persist_resources(db, user.id, ctx.connection.id, "ec2", ctx.region, items)
        ctx.connection.last_synced_at = utcnow()
        db.commit()

        status = "ok" if items else "empty"
        message = (
            f"Discovered {len(items)} EC2 instance(s) in {ctx.region}."
            if items
            else f"No EC2 instances found in {ctx.region}."
        )
        payload = ResourceEnvelope(
            status=status,
            data_origin="aws_live",
            region=ctx.region,
            retrieved_at=utcnow_iso(),
            message=message,
            count=len(items),
            items=items,
        ).model_dump()
        set_cached_payload(db, user.id, ctx.connection.id, suffix, payload, get_settings().discovery_cache_ttl_seconds)
        return ResourceEnvelope(**payload)
    except Exception as exc:
        status, code, msg = classify_aws_error(exc)
        logger.warning("EC2 discovery failed for user=%s conn=%s (%s): %s", user.id, ctx.connection.id, code, msg)
        return ResourceEnvelope(
            status=status,
            data_origin="unavailable",
            region=ctx.region,
            retrieved_at=utcnow_iso(),
            message=msg,
            error_code=code,
            count=0,
            items=[],
        )


def _fetch_s3_daily_metric(cw_client, bucket_name: str, metric_name: str, storage_type: str) -> Optional[int]:
    try:
        end = utcnow()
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


def discover_s3(
    db: Session,
    user: User,
    region: Optional[str] = None,
    connection_id: Optional[int] = None,
    force_refresh: bool = False,
) -> ResourceEnvelope:
    try:
        ctx = get_customer_context(db, user, region_override=region, connection_id=connection_id)
    except ConnectionAccessDeniedError:
        raise
    except Exception as exc:
        status, code, msg = classify_aws_error(exc)
        return ResourceEnvelope(
            status=status,
            data_origin="unavailable",
            region=region or get_settings().aws_region,
            retrieved_at=utcnow_iso(),
            message=msg,
            error_code=code,
            count=0,
            items=[],
        )

    suffix = f"discovery:s3:{ctx.region}"
    if not force_refresh:
        cached = get_cached_payload(db, user.id, ctx.connection.id, suffix)
        if cached:
            cached["data_origin"] = "aws_cached"
            return ResourceEnvelope(**cached)

    try:
        s3 = ctx.client("s3")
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
                versioning_status = s3.get_bucket_versioning(Bucket=name).get("Status", "Disabled")
            except Exception:
                pass

            encryption_enabled = None
            try:
                s3.get_bucket_encryption(Bucket=name)
                encryption_enabled = True
            except Exception as ce:
                code = getattr(ce, "response", {}).get("Error", {}).get("Code", "")
                if code == "ServerSideEncryptionConfigurationNotFoundError":
                    encryption_enabled = False

            public_blocked = None
            try:
                pab = s3.get_public_access_block(Bucket=name).get("PublicAccessBlockConfiguration", {})
                public_blocked = all(
                    bool(pab.get(k, False))
                    for k in ("BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets")
                )
            except Exception as ce:
                code = getattr(ce, "response", {}).get("Error", {}).get("Code", "")
                if code == "NoSuchPublicAccessBlockConfiguration":
                    public_blocked = False

            storage_bytes = None
            object_count = None
            storage_note = "S3 CloudWatch storage metrics update once every 24 hours."
            if bucket_region != "unknown":
                cw_bucket = ctx.client("cloudwatch", region_override=bucket_region)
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

        _persist_resources(db, user.id, ctx.connection.id, "s3", ctx.region, items)
        status = "ok" if items else "empty"
        message = (
            f"Discovered {len(items)} S3 bucket(s) in your AWS account."
            if items
            else "No S3 buckets found in your AWS account."
        )
        payload = ResourceEnvelope(
            status=status,
            data_origin="aws_live",
            region=ctx.region,
            retrieved_at=utcnow_iso(),
            message=message,
            count=len(items),
            items=items,
        ).model_dump()
        set_cached_payload(db, user.id, ctx.connection.id, suffix, payload, get_settings().discovery_cache_ttl_seconds)
        return ResourceEnvelope(**payload)
    except Exception as exc:
        status, code, msg = classify_aws_error(exc)
        logger.warning("S3 discovery failed for user=%s (%s): %s", user.id, code, msg)
        return ResourceEnvelope(
            status=status,
            data_origin="unavailable",
            region=ctx.region,
            retrieved_at=utcnow_iso(),
            message=msg,
            error_code=code,
            count=0,
            items=[],
        )


def discover_ebs(
    db: Session,
    user: User,
    region: Optional[str] = None,
    connection_id: Optional[int] = None,
    force_refresh: bool = False,
) -> ResourceEnvelope:
    try:
        ctx = get_customer_context(db, user, region_override=region, connection_id=connection_id)
    except ConnectionAccessDeniedError:
        raise
    except Exception as exc:
        status, code, msg = classify_aws_error(exc)
        return ResourceEnvelope(
            status=status,
            data_origin="unavailable",
            region=region or get_settings().aws_region,
            retrieved_at=utcnow_iso(),
            message=msg,
            error_code=code,
            count=0,
            items=[],
        )

    suffix = f"discovery:ebs:{ctx.region}"
    if not force_refresh:
        cached = get_cached_payload(db, user.id, ctx.connection.id, suffix)
        if cached:
            cached["data_origin"] = "aws_cached"
            return ResourceEnvelope(**cached)

    try:
        ec2 = ctx.client("ec2")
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
                    key=lambda s: s.get("StartTime") or utcnow().replace(year=1970),
                    reverse=True,
                )
                model = EbsVolumeOut(
                    volume_id=vid,
                    volume_type=vol.get("VolumeType", "unknown"),
                    size_gb=int(vol.get("Size", 0)),
                    state=vol.get("State", "unknown"),
                    availability_zone=vol.get("AvailabilityZone", ""),
                    region=ctx.region,
                    encrypted=bool(vol.get("Encrypted", False)),
                    attached_instance_id=att.get("InstanceId"),
                    attachment_state=att.get("State"),
                    snapshot_count=len(snaps),
                    latest_snapshot_id=snaps[0].get("SnapshotId") if snaps else None,
                )
                items.append(model.model_dump())

        _persist_resources(db, user.id, ctx.connection.id, "ebs", ctx.region, items)
        status = "ok" if items else "empty"
        message = (
            f"Discovered {len(items)} EBS volume(s) in {ctx.region}."
            if items
            else f"No EBS volumes found in {ctx.region}."
        )
        payload = ResourceEnvelope(
            status=status,
            data_origin="aws_live",
            region=ctx.region,
            retrieved_at=utcnow_iso(),
            message=message,
            count=len(items),
            items=items,
        ).model_dump()
        set_cached_payload(db, user.id, ctx.connection.id, suffix, payload, get_settings().discovery_cache_ttl_seconds)
        return ResourceEnvelope(**payload)
    except Exception as exc:
        status, code, msg = classify_aws_error(exc)
        logger.warning("EBS discovery failed for user=%s (%s): %s", user.id, code, msg)
        return ResourceEnvelope(
            status=status,
            data_origin="unavailable",
            region=ctx.region,
            retrieved_at=utcnow_iso(),
            message=msg,
            error_code=code,
            count=0,
            items=[],
        )


def discover_rds(
    db: Session,
    user: User,
    region: Optional[str] = None,
    connection_id: Optional[int] = None,
    force_refresh: bool = False,
) -> ResourceEnvelope:
    try:
        ctx = get_customer_context(db, user, region_override=region, connection_id=connection_id)
    except ConnectionAccessDeniedError:
        raise
    except Exception as exc:
        status, code, msg = classify_aws_error(exc)
        return ResourceEnvelope(
            status=status,
            data_origin="unavailable",
            region=region or get_settings().aws_region,
            retrieved_at=utcnow_iso(),
            message=msg,
            error_code=code,
            count=0,
            items=[],
        )

    suffix = f"discovery:rds:{ctx.region}"
    if not force_refresh:
        cached = get_cached_payload(db, user.id, ctx.connection.id, suffix)
        if cached:
            cached["data_origin"] = "aws_cached"
            return ResourceEnvelope(**cached)

    try:
        rds = ctx.client("rds")
        paginator = rds.get_paginator("describe_db_instances")
        items: List[Dict[str, Any]] = []
        seen_ids = set()
        for page in paginator.paginate():
            for db_inst in page.get("DBInstances", []):
                ident = db_inst["DBInstanceIdentifier"]
                seen_ids.add(ident)
                model = RdsInstanceOut(
                    db_identifier=ident,
                    engine=db_inst.get("Engine", "unknown"),
                    engine_version=db_inst.get("EngineVersion"),
                    instance_class=db_inst.get("DBInstanceClass", "unknown"),
                    status=db_inst.get("DBInstanceStatus", "unknown"),
                    allocated_storage_gb=db_inst.get("AllocatedStorage"),
                    storage_type=db_inst.get("StorageType"),
                    multi_az=bool(db_inst.get("MultiAZ", False)),
                    region=ctx.region,
                )
                items.append(model.model_dump())

        # Also inspect Aurora / RDS DB clusters when permitted
        try:
            cluster_paginator = rds.get_paginator("describe_db_clusters")
            for page in cluster_paginator.paginate():
                for cl in page.get("DBClusters", []):
                    cid = cl["DBClusterIdentifier"]
                    if cid in seen_ids:
                        continue
                    items.append(
                        RdsInstanceOut(
                            db_identifier=cid,
                            engine=f"{cl.get('Engine', 'aurora')} (cluster)",
                            engine_version=cl.get("EngineVersion"),
                            instance_class=cl.get("DBClusterInstanceClass", "serverless/cluster"),
                            status=cl.get("Status", "unknown"),
                            allocated_storage_gb=cl.get("AllocatedStorage"),
                            storage_type="aurora-cluster",
                            multi_az=bool(cl.get("MultiAZ", False)),
                            region=ctx.region,
                        ).model_dump()
                    )
        except Exception:
            pass

        _persist_resources(db, user.id, ctx.connection.id, "rds", ctx.region, items)
        status = "ok" if items else "empty"
        message = (
            f"Discovered {len(items)} RDS database(s)/cluster(s) in {ctx.region}."
            if items
            else f"No RDS databases found in {ctx.region}."
        )
        payload = ResourceEnvelope(
            status=status,
            data_origin="aws_live",
            region=ctx.region,
            retrieved_at=utcnow_iso(),
            message=message,
            count=len(items),
            items=items,
        ).model_dump()
        set_cached_payload(db, user.id, ctx.connection.id, suffix, payload, get_settings().discovery_cache_ttl_seconds)
        return ResourceEnvelope(**payload)
    except Exception as exc:
        status, code, msg = classify_aws_error(exc)
        logger.warning("RDS discovery failed for user=%s (%s): %s", user.id, code, msg)
        return ResourceEnvelope(
            status=status,
            data_origin="unavailable",
            region=ctx.region,
            retrieved_at=utcnow_iso(),
            message=msg,
            error_code=code,
            count=0,
            items=[],
        )


def discover_lambda(
    db: Session,
    user: User,
    region: Optional[str] = None,
    connection_id: Optional[int] = None,
    force_refresh: bool = False,
) -> ResourceEnvelope:
    try:
        ctx = get_customer_context(db, user, region_override=region, connection_id=connection_id)
    except ConnectionAccessDeniedError:
        raise
    except Exception as exc:
        status, code, msg = classify_aws_error(exc)
        return ResourceEnvelope(
            status=status,
            data_origin="unavailable",
            region=region or get_settings().aws_region,
            retrieved_at=utcnow_iso(),
            message=msg,
            error_code=code,
            count=0,
            items=[],
        )

    suffix = f"discovery:lambda:{ctx.region}"
    if not force_refresh:
        cached = get_cached_payload(db, user.id, ctx.connection.id, suffix)
        if cached:
            cached["data_origin"] = "aws_cached"
            return ResourceEnvelope(**cached)

    try:
        lam = ctx.client("lambda")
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
                    region=ctx.region,
                )
                items.append(model.model_dump())

        _persist_resources(db, user.id, ctx.connection.id, "lambda", ctx.region, items)
        status = "ok" if items else "empty"
        message = (
            f"Discovered {len(items)} Lambda function(s) in {ctx.region}."
            if items
            else f"No Lambda functions found in {ctx.region}."
        )
        payload = ResourceEnvelope(
            status=status,
            data_origin="aws_live",
            region=ctx.region,
            retrieved_at=utcnow_iso(),
            message=message,
            count=len(items),
            items=items,
        ).model_dump()
        set_cached_payload(db, user.id, ctx.connection.id, suffix, payload, get_settings().discovery_cache_ttl_seconds)
        return ResourceEnvelope(**payload)
    except Exception as exc:
        status, code, msg = classify_aws_error(exc)
        logger.warning("Lambda discovery failed for user=%s (%s): %s", user.id, code, msg)
        return ResourceEnvelope(
            status=status,
            data_origin="unavailable",
            region=ctx.region,
            retrieved_at=utcnow_iso(),
            message=msg,
            error_code=code,
            count=0,
            items=[],
        )


def refresh_all_resources(
    db: Session,
    user: User,
    region: Optional[str] = None,
    connection_id: Optional[int] = None,
) -> Dict[str, ResourceEnvelope]:
    try:
        ctx = get_customer_context(db, user, region_override=region, connection_id=connection_id)
        clear_tenant_cache(db, user.id, ctx.connection.id, suffix_prefix="discovery:")
        target_region = ctx.region
        conn_id = ctx.connection.id
    except ConnectionAccessDeniedError:
        raise
    except Exception:
        target_region = region
        conn_id = connection_id

    return {
        "ec2": discover_ec2(db, user, region=target_region, connection_id=conn_id, force_refresh=True),
        "s3": discover_s3(db, user, region=target_region, connection_id=conn_id, force_refresh=True),
        "ebs": discover_ebs(db, user, region=target_region, connection_id=conn_id, force_refresh=True),
        "rds": discover_rds(db, user, region=target_region, connection_id=conn_id, force_refresh=True),
        "lambda": discover_lambda(db, user, region=target_region, connection_id=conn_id, force_refresh=True),
    }
