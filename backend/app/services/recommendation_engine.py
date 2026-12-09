"""Tenant-isolated transparent rule-based optimization recommendation engine."""

import json
import logging
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import RecommendationRecord, User
from app.schemas.recommendations import RecommendationOut, RecommendationsResponse
from app.services.aws_client import (
    ConnectionAccessDeniedError,
    classify_aws_error,
    get_customer_context,
    utcnow,
    utcnow_iso,
)
from app.services.cloudwatch_service import get_resource_metrics
from app.services.discovery_service import (
    discover_ebs,
    discover_ec2,
    discover_lambda,
    discover_rds,
    discover_s3,
)


logger = logging.getLogger("cloudpulse.recommendations")

AP_SOUTH_1_EC2_HOURLY: Dict[str, float] = {
    "t4g.micro": 0.0056,
    "t4g.small": 0.0112,
    "t3.micro": 0.0112,
    "t3.small": 0.0224,
    "t3.medium": 0.0448,
    "t3.large": 0.0896,
    "t2.micro": 0.0124,
    "t2.small": 0.0248,
    "t2.medium": 0.0496,
    "m7i-flex.large": 0.10075,
    "c7i-flex.large": 0.08479,
}

EC2_DOWNSIZE_TARGET: Dict[str, str] = {
    "t3.large": "t3.medium",
    "t3.medium": "t3.small",
    "t3.small": "t3.micro",
    "t4g.small": "t4g.micro",
    "t2.medium": "t2.small",
    "t2.small": "t2.micro",
    "m7i-flex.large": "t3.small",
    "c7i-flex.large": "t3.small",
}

HOURS_PER_MONTH = 730.0
EBS_RATE_PER_GB_MO = {"gp3": 0.08, "gp2": 0.10, "io1": 0.125, "io2": 0.125, "st1": 0.045, "sc1": 0.015}


def _persist_recommendations(
    db: Session,
    user_id: int,
    connection_id: int,
    recs: List[RecommendationOut],
) -> None:
    db.query(RecommendationRecord).filter(
        RecommendationRecord.user_id == user_id,
        RecommendationRecord.aws_connection_id == connection_id,
    ).delete(synchronize_session=False)
    now = utcnow()
    for rec in recs:
        db.add(
            RecommendationRecord(
                user_id=user_id,
                aws_connection_id=connection_id,
                rec_key=rec.rec_key,
                resource_id=rec.resource_id,
                recommendation_type=rec.resource_type,
                details=json.dumps(rec.model_dump(), default=str),
                estimated_savings=rec.estimated_monthly_savings_usd,
                created_at=now,
            )
        )
    db.commit()


def generate_recommendations(
    db: Session,
    user: User,
    region: Optional[str] = None,
    connection_id: Optional[int] = None,
    force_refresh: bool = False,
    prefetched: Optional[Dict[str, object]] = None,
) -> RecommendationsResponse:
    """Evaluate customer resources and 7-day CloudWatch history for the authenticated tenant."""
    try:
        ctx = get_customer_context(db, user, region_override=region, connection_id=connection_id)
    except ConnectionAccessDeniedError:
        raise
    except Exception as exc:
        status, code, msg = classify_aws_error(exc)
        return RecommendationsResponse(
            status=status,
            data_origin="unavailable",
            region=region or get_settings().aws_region,
            retrieved_at=utcnow_iso(),
            message=msg,
            error_code=code,
        )

    target_region = ctx.region
    conn_id = ctx.connection.id

    ec2_res = (prefetched or {}).get("ec2") or discover_ec2(db, user, region=target_region, connection_id=conn_id, force_refresh=force_refresh)
    ebs_res = (prefetched or {}).get("ebs") or discover_ebs(db, user, region=target_region, connection_id=conn_id, force_refresh=force_refresh)
    rds_res = (prefetched or {}).get("rds") or discover_rds(db, user, region=target_region, connection_id=conn_id, force_refresh=force_refresh)
    lam_res = (prefetched or {}).get("lambda") or discover_lambda(db, user, region=target_region, connection_id=conn_id, force_refresh=force_refresh)
    s3_res = (prefetched or {}).get("s3") or discover_s3(db, user, region=target_region, connection_id=conn_id, force_refresh=force_refresh)

    envelopes = [ec2_res, ebs_res, rds_res, lam_res, s3_res]
    if all(env.status == "unavailable" for env in envelopes):
        return RecommendationsResponse(
            status="unavailable",
            data_origin="unavailable",
            region=target_region,
            retrieved_at=utcnow_iso(),
            message=ec2_res.message or "AWS discovery is unavailable; cannot generate recommendations without real resource data.",
            error_code=ec2_res.error_code,
        )

    recommendations: List[RecommendationOut] = []

    for inst in ec2_res.items:
        if inst.get("state") != "running":
            continue
        iid = inst["instance_id"]
        itype = inst.get("instance_type", "unknown")
        metrics = get_resource_metrics(db, user, "ec2", iid, time_range="7d", region=target_region, connection_id=conn_id, force_refresh=force_refresh)
        cpu_series = next((s for s in metrics.series if s.metric_name == "CPUUtilization"), None)
        net_in = next((s for s in metrics.series if s.metric_name == "NetworkIn"), None)
        net_out = next((s for s in metrics.series if s.metric_name == "NetworkOut"), None)

        if cpu_series and cpu_series.available and cpu_series.average_value is not None:
            avg_cpu = cpu_series.average_value
            max_cpu = cpu_series.max_value or avg_cpu
            total_net_mb = round(
                (sum(p.value or 0.0 for p in (net_in.datapoints if net_in else []))
                 + sum(p.value or 0.0 for p in (net_out.datapoints if net_out else [])))
                / (1024 * 1024),
                2,
            )

            if avg_cpu < 2.0 and max_cpu < 10.0 and total_net_mb < 35.0:
                hourly = AP_SOUTH_1_EC2_HOURLY.get(itype)
                est_savings = round(hourly * HOURS_PER_MONTH, 2) if hourly else None
                recommendations.append(
                    RecommendationOut(
                        rec_key=f"ec2-idle:{iid}",
                        resource_id=iid,
                        resource_type="EC2",
                        reason=f"Instance averaged {avg_cpu:.2f}% CPU (peak {max_cpu:.2f}%) and {total_net_mb} MB total network traffic over 7 days, indicating it may be idle.",
                        supporting_metrics={
                            "cpu_avg_pct": avg_cpu,
                            "cpu_max_pct": max_cpu,
                            "network_total_mb_7d": total_net_mb,
                            "datapoint_count": len(cpu_series.datapoints),
                        },
                        observation_period="Last 7 days (CloudWatch 1h intervals)",
                        current_configuration=f"{itype} ({inst.get('state')})",
                        suggested_action="Verify whether any scheduled jobs or listeners depend on this instance; if unused, stop it or schedule off-hours shutdown.",
                        estimated_monthly_savings_usd=est_savings,
                        savings_note=(
                            f"Estimated on-demand compute savings in {target_region} if stopped 100% of the month."
                            if est_savings is not None
                            else "Instance rate not in reference catalog; savings not estimated."
                        ),
                        confidence_level="high" if len(cpu_series.datapoints) >= 24 else "medium",
                        risk_level="medium",
                        console_action_hint=f"AWS Console -> EC2 -> Instances -> Select {iid} -> Instance state -> Stop instance (manual review required).",
                    )
                )
            elif avg_cpu < 10.0 and max_cpu < 25.0 and itype in EC2_DOWNSIZE_TARGET:
                target_type = EC2_DOWNSIZE_TARGET[itype]
                cur_hr = AP_SOUTH_1_EC2_HOURLY.get(itype)
                tgt_hr = AP_SOUTH_1_EC2_HOURLY.get(target_type)
                est_savings = round((cur_hr - tgt_hr) * HOURS_PER_MONTH, 2) if (cur_hr and tgt_hr) else None
                recommendations.append(
                    RecommendationOut(
                        rec_key=f"ec2-downsize:{iid}",
                        resource_id=iid,
                        resource_type="EC2",
                        reason=f"Consistently low CPU utilization ({avg_cpu:.2f}% avg, {max_cpu:.2f}% peak over 7 days) suggests capacity headroom for downsizing.",
                        supporting_metrics={
                            "cpu_avg_pct": avg_cpu,
                            "cpu_max_pct": max_cpu,
                            "network_total_mb_7d": total_net_mb,
                            "datapoint_count": len(cpu_series.datapoints),
                        },
                        observation_period="Last 7 days (CloudWatch 1h intervals)",
                        current_configuration=f"{itype}",
                        suggested_action=f"Consider downsizing from {itype} to {target_type} after verifying memory usage (RAM metrics require CloudWatch Agent).",
                        estimated_monthly_savings_usd=est_savings,
                        savings_note=f"Estimated on-demand Linux compute difference in {target_region}; verify RAM footprint before resizing.",
                        confidence_level="medium",
                        risk_level="medium",
                        console_action_hint=f"AWS Console -> EC2 -> Instances -> Select {iid} -> Stop -> Actions -> Instance settings -> Change instance type.",
                    )
                )

    for vol in ebs_res.items:
        vid = vol["volume_id"]
        vtype = vol.get("volume_type", "unknown")
        size_gb = int(vol.get("size_gb", 0))
        if vol.get("state") == "available" and not vol.get("attached_instance_id"):
            rate = EBS_RATE_PER_GB_MO.get(vtype, 0.08)
            est_savings = round(size_gb * rate, 2) if size_gb > 0 else None
            recommendations.append(
                RecommendationOut(
                    rec_key=f"ebs-unattached:{vid}",
                    resource_id=vid,
                    resource_type="EBS",
                    reason=f"EBS volume ({size_gb} GiB {vtype}) is in 'available' state and not attached to any EC2 instance.",
                    supporting_metrics={
                        "state": vol.get("state"),
                        "size_gb": size_gb,
                        "volume_type": vtype,
                        "snapshot_count": vol.get("snapshot_count", 0),
                    },
                    observation_period="Current EBS attachment state + snapshot inventory",
                    current_configuration=f"{size_gb} GiB {vtype} (unattached)",
                    suggested_action="Confirm data is backed up (create an EBS snapshot if snapshot_count is 0), then delete the unused volume.",
                    estimated_monthly_savings_usd=est_savings,
                    savings_note=f"Estimated at ~${rate}/GB-month for {vtype} in {target_region}; snapshots cost ~$0.05/GB-month.",
                    confidence_level="high",
                    risk_level="medium" if vol.get("snapshot_count", 0) > 0 else "high",
                    console_action_hint=f"AWS Console -> EC2 -> Volumes -> Select {vid} -> Actions -> Create snapshot (then Delete volume once verified).",
                )
            )
        elif vtype == "gp2" and size_gb > 0:
            est_savings = round(size_gb * (0.10 - 0.08), 2)
            recommendations.append(
                RecommendationOut(
                    rec_key=f"ebs-gp2-to-gp3:{vid}",
                    resource_id=vid,
                    resource_type="EBS",
                    reason=f"Volume uses legacy gp2 ({size_gb} GiB) instead of gp3, which offers baseline 3,000 IOPS at ~20% lower storage cost per GiB.",
                    supporting_metrics={"volume_type": vtype, "size_gb": size_gb, "state": vol.get("state")},
                    observation_period="Current volume configuration",
                    current_configuration=f"{size_gb} GiB gp2",
                    suggested_action="Modify volume type from gp2 to gp3 (online modification supported with zero downtime in most cases).",
                    estimated_monthly_savings_usd=est_savings,
                    savings_note=f"Estimated storage rate delta ($0.10 -> $0.08/GB-month) in {target_region}.",
                    confidence_level="high",
                    risk_level="low",
                    console_action_hint=f"AWS Console -> EC2 -> Volumes -> Select {vid} -> Actions -> Modify volume -> Type: gp3.",
                )
            )

    for db_inst in rds_res.items:
        db_id = db_inst["db_identifier"]
        if db_inst.get("status") != "available":
            continue
        metrics = get_resource_metrics(db, user, "rds", db_id, time_range="7d", region=target_region, connection_id=conn_id, force_refresh=force_refresh)
        cpu_s = next((s for s in metrics.series if s.metric_name == "CPUUtilization"), None)
        conn_s = next((s for s in metrics.series if s.metric_name == "DatabaseConnections"), None)
        if cpu_s and cpu_s.available and cpu_s.average_value is not None:
            avg_cpu = cpu_s.average_value
            avg_conn = conn_s.average_value if (conn_s and conn_s.available) else None
            if avg_cpu < 10.0 and (avg_conn is None or avg_conn <= 1.0):
                recommendations.append(
                    RecommendationOut(
                        rec_key=f"rds-underutilized:{db_id}",
                        resource_id=db_id,
                        resource_type="RDS",
                        reason=f"RDS instance averaged {avg_cpu:.2f}% CPU and {avg_conn if avg_conn is not None else 'N/A'} connections over 7 days.",
                        supporting_metrics={"cpu_avg_pct": avg_cpu, "db_connections_avg": avg_conn},
                        observation_period="Last 7 days (CloudWatch 1h intervals)",
                        current_configuration=f"{db_inst.get('instance_class')} ({db_inst.get('engine')})",
                        suggested_action="Review workload schedule; consider temporarily stopping non-production RDS instances or downsizing instance class.",
                        estimated_monthly_savings_usd=None,
                        savings_note="Exact RDS savings depend on license/Multi-AZ/storage configuration; use What-If Simulator to model downsizing.",
                        confidence_level="medium",
                        risk_level="medium",
                        console_action_hint=f"AWS Console -> RDS -> Databases -> Select {db_id} -> Actions -> Stop temporarily or Modify.",
                    )
                )

    for fn in lam_res.items:
        fname = fn["function_name"]
        timeout_ms = (fn.get("timeout_seconds") or 3) * 1000
        metrics = get_resource_metrics(db, user, "lambda", fname, time_range="7d", region=target_region, connection_id=conn_id, force_refresh=force_refresh)
        inv_s = next((s for s in metrics.series if s.metric_name == "Invocations"), None)
        dur_s = next((s for s in metrics.series if s.metric_name == "Duration"), None)
        err_s = next((s for s in metrics.series if s.metric_name == "Errors"), None)

        total_inv = sum(p.value or 0.0 for p in (inv_s.datapoints if inv_s else []))
        total_err = sum(p.value or 0.0 for p in (err_s.datapoints if err_s else []))
        avg_dur = dur_s.average_value if (dur_s and dur_s.available) else None

        if total_inv > 0 and (total_err / total_inv) > 0.05:
            err_pct = round((total_err / total_inv) * 100.0, 2)
            recommendations.append(
                RecommendationOut(
                    rec_key=f"lambda-errors:{fname}",
                    resource_id=fname,
                    resource_type="Lambda",
                    reason=f"Lambda function had a {err_pct}% error rate ({int(total_err)} errors out of {int(total_inv)} invocations) over 7 days.",
                    supporting_metrics={"invocations_7d": int(total_inv), "errors_7d": int(total_err), "error_rate_pct": err_pct},
                    observation_period="Last 7 days",
                    current_configuration=f"{fn.get('runtime')} / {fn.get('memory_mb')} MB / {fn.get('timeout_seconds')}s timeout",
                    suggested_action="Inspect CloudWatch Logs to resolve failing invocations and prevent wasted retry duration charges.",
                    estimated_monthly_savings_usd=None,
                    savings_note="Reliability & wasted-invocation improvement; dollar impact depends on retry policy.",
                    confidence_level="high",
                    risk_level="low",
                    console_action_hint=f"AWS Console -> Lambda -> Functions -> {fname} -> Monitor -> View CloudWatch logs.",
                )
            )
        if avg_dur is not None and timeout_ms > 0 and avg_dur > 0.75 * timeout_ms:
            recommendations.append(
                RecommendationOut(
                    rec_key=f"lambda-duration:{fname}",
                    resource_id=fname,
                    resource_type="Lambda",
                    reason=f"Average execution duration ({avg_dur:.1f} ms) is above 75% of configured timeout ({timeout_ms} ms).",
                    supporting_metrics={"avg_duration_ms": avg_dur, "timeout_ms": timeout_ms},
                    observation_period="Last 7 days",
                    current_configuration=f"{fn.get('memory_mb')} MB / {fn.get('timeout_seconds')}s timeout",
                    suggested_action="Profile function bottlenecks or test whether higher memory reduces total GB-seconds duration cost.",
                    estimated_monthly_savings_usd=None,
                    savings_note="Duration tuning requires benchmark testing; no automated dollar savings claimed.",
                    confidence_level="medium",
                    risk_level="low",
                    console_action_hint=f"AWS Console -> Lambda -> Functions -> {fname} -> Configuration -> General configuration.",
                )
            )

    for bucket in s3_res.items:
        bname = bucket["bucket_name"]
        size_bytes = bucket.get("storage_bytes")
        if size_bytes is not None and size_bytes > 5 * 1024**3:
            size_gb = round(size_bytes / (1024**3), 2)
            recommendations.append(
                RecommendationOut(
                    rec_key=f"s3-lifecycle:{bname}",
                    resource_id=bname,
                    resource_type="S3",
                    reason=f"Bucket stores ~{size_gb} GiB in StandardStorage; infrequently accessed objects may benefit from Lifecycle rules or Intelligent-Tiering.",
                    supporting_metrics={"standard_storage_gb": size_gb, "object_count": bucket.get("object_count")},
                    observation_period="Latest daily S3 CloudWatch storage metric",
                    current_configuration=f"StandardStorage ({size_gb} GiB), Versioning={bucket.get('versioning_status')}",
                    suggested_action="Add an S3 Lifecycle rule to transition older/noncurrent objects to Standard-IA or Glacier Instant Retrieval after 30-90 days.",
                    estimated_monthly_savings_usd=None,
                    savings_note="Savings depend on object access frequency and minimum object size (>128 KB).",
                    confidence_level="medium",
                    risk_level="low",
                    console_action_hint=f"AWS Console -> S3 -> {bname} -> Management -> Create lifecycle rule.",
                )
            )

    _persist_recommendations(db, user.id, conn_id, recommendations)
    calculable = [r.estimated_monthly_savings_usd for r in recommendations if r.estimated_monthly_savings_usd is not None]
    total_est = round(sum(calculable), 2) if calculable else None
    status = "ok" if recommendations else "empty"
    message = (
        f"Generated {len(recommendations)} explainable recommendation(s) from live AWS configuration and 7-day CloudWatch history."
        if recommendations
        else "No optimization issues detected across your currently discovered resources."
    )

    return RecommendationsResponse(
        status=status,
        data_origin="aws_live",
        region=target_region,
        retrieved_at=utcnow_iso(),
        message=message,
        total_estimated_monthly_savings_usd=total_est,
        count=len(recommendations),
        items=recommendations,
    )
