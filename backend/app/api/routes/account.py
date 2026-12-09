"""Account connection, settings, and overview dashboard aggregation endpoints."""

from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.db.database import get_db
from app.db.models import AppSetting, AuditLog, User
from app.schemas.aws import AccountConnectionStatus, SettingsOut, SettingsUpdateRequest
from app.services.aws_client import (
    check_account_connection,
    clear_cache_prefix,
    get_active_budget_target,
    get_active_region,
    utcnow_iso,
)
from app.services.cost_explorer_service import get_cost_analysis
from app.services.discovery_service import (
    discover_ebs,
    discover_ec2,
    discover_lambda,
    discover_rds,
    discover_s3,
)
from app.services.recommendation_engine import generate_recommendations


router = APIRouter(tags=["account-and-overview"])


@router.get("/account/status", response_model=AccountConnectionStatus)
def account_status(
    region: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return check_account_connection(db, region=region)


@router.get("/account/settings", response_model=SettingsOut)
def get_account_settings(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    settings = get_settings()
    return SettingsOut(
        aws_region=get_active_region(db),
        aws_profile=settings.aws_profile or "(Default Boto3 Chain / EC2 IAM Role)",
        monthly_budget_usd=get_active_budget_target(db),
        cost_explorer_cache_ttl_seconds=settings.cost_explorer_cache_ttl_seconds,
        discovery_cache_ttl_seconds=settings.discovery_cache_ttl_seconds,
        cloudwatch_cache_ttl_seconds=settings.cloudwatch_cache_ttl_seconds,
    )


@router.put("/account/settings", response_model=SettingsOut)
def update_account_settings(
    body: SettingsUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if body.aws_region is not None:
        row = db.query(AppSetting).filter(AppSetting.key == "aws_region").first()
        if row:
            row.value = body.aws_region.strip()
        else:
            db.add(AppSetting(key="aws_region", value=body.aws_region.strip()))
        clear_cache_prefix(db, "discovery:")
        clear_cache_prefix(db, "cw:")

    if body.monthly_budget_usd is not None:
        row = db.query(AppSetting).filter(AppSetting.key == "monthly_budget_usd").first()
        if row:
            row.value = str(body.monthly_budget_usd)
        else:
            db.add(AppSetting(key="monthly_budget_usd", value=str(body.monthly_budget_usd)))

    db.add(
        AuditLog(
            actor=current_user.username,
            action="update_settings",
            status="success",
            detail=f"region={body.aws_region}, budget={body.monthly_budget_usd}",
        )
    )
    db.commit()
    return get_account_settings(db=db, _=current_user)


@router.get("/overview")
def get_overview(
    force_refresh: bool = Query(default=False),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Aggregate overview metrics without fabricating values when AWS APIs are unavailable."""
    region = get_active_region(db)
    connection = check_account_connection(db, region=region)
    ec2 = discover_ec2(db, region=region, force_refresh=force_refresh)
    s3 = discover_s3(db, region=region, force_refresh=force_refresh)
    ebs = discover_ebs(db, region=region, force_refresh=force_refresh)
    rds = discover_rds(db, region=region, force_refresh=force_refresh)
    lam = discover_lambda(db, region=region, force_refresh=force_refresh)
    costs = get_cost_analysis(db, granularity="MONTHLY", force_refresh=False)
    recs = generate_recommendations(
        db,
        region=region,
        force_refresh=False,
        prefetched={"ec2": ec2, "s3": s3, "ebs": ebs, "rds": rds, "lambda": lam},
    )

    def _count_or_none(env):
        return env.count if env.status in {"ok", "empty"} else None

    ec2_count = _count_or_none(ec2)
    running_ec2 = (
        sum(1 for i in ec2.items if i.get("state") == "running")
        if ec2.status in {"ok", "empty"}
        else None
    )
    s3_count = _count_or_none(s3)
    ebs_count = _count_or_none(ebs)
    rds_count = _count_or_none(rds)
    lambda_count = _count_or_none(lam)

    known_counts = [c for c in (ec2_count, s3_count, ebs_count, rds_count, lambda_count) if c is not None]
    total_discovered = sum(known_counts) if len(known_counts) == 5 else None

    # Build honest EC2 CPU summary from discovered running instances
    cpu_points = [
        {"name": i.get("name") or i["instance_id"], "cpu_avg": i["cpu_utilization_avg"]}
        for i in ec2.items
        if i.get("cpu_utilization_avg") is not None
    ]

    return {
        "retrieved_at": utcnow_iso(),
        "region": region,
        "connection": connection.model_dump(),
        "counts": {
            "total_discovered": total_discovered,
            "ec2_total": ec2_count,
            "ec2_running": running_ec2,
            "s3_buckets": s3_count,
            "ebs_volumes": ebs_count,
            "rds_databases": rds_count,
            "lambda_functions": lambda_count,
        },
        "service_statuses": {
            "ec2": {"status": ec2.status, "message": ec2.message, "error_code": ec2.error_code},
            "s3": {"status": s3.status, "message": s3.message, "error_code": s3.error_code},
            "ebs": {"status": ebs.status, "message": ebs.message, "error_code": ebs.error_code},
            "rds": {"status": rds.status, "message": rds.message, "error_code": rds.error_code},
            "lambda": {"status": lam.status, "message": lam.message, "error_code": lam.error_code},
        },
        "costs": costs.model_dump(),
        "utilization_snapshot": cpu_points,
        "recommendations": {
            "status": recs.status,
            "message": recs.message,
            "error_code": recs.error_code,
            "count": recs.count,
            "total_estimated_monthly_savings_usd": recs.total_estimated_monthly_savings_usd,
            "recent": [r.model_dump() for r in recs.items[:5]],
        },
    }
