"""Tenant-isolated account connection status, settings, and overview dashboard routes."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.db.database import get_db
from app.db.models import AuditLog, User
from app.schemas.aws import AccountConnectionStatus, SettingsOut, SettingsUpdateRequest
from app.services import demo_service
from app.services.aws_client import (
    AwsConnectionRequiredError,
    ConnectionAccessDeniedError,
    clear_tenant_cache,
    get_active_customer_connection,
    get_customer_context,
    utcnow_iso,
)
from app.services.connection_service import mask_account_id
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


def _build_account_status(
    db: Session,
    current_user: User,
    region: Optional[str] = None,
    connection_id: Optional[int] = None,
    demo: bool = False,
) -> AccountConnectionStatus:
    if demo:
        return AccountConnectionStatus(**demo_service.get_demo_overview()["connection"])

    settings = get_settings()
    try:
        ctx = get_customer_context(db, current_user, region_override=region, connection_id=connection_id)
        return AccountConnectionStatus(
            connected=True,
            connection_id=ctx.connection.id,
            credential_source="Cross-Account STS AssumeRole (ExternalId Verified)",
            region=ctx.region,
            account_id_masked=mask_account_id(ctx.connection.aws_account_id),
            caller_arn_type="Customer Read-Only IAM Role",
            connection_status=ctx.connection.connection_status,
            connected_at=ctx.connection.connected_at.isoformat() if ctx.connection.connected_at else None,
            last_verified_at=ctx.connection.last_verified_at.isoformat() if ctx.connection.last_verified_at else None,
            last_synced_at=ctx.connection.last_synced_at.isoformat() if ctx.connection.last_synced_at else None,
            message=f"Connected to your AWS account ({mask_account_id(ctx.connection.aws_account_id)}) via STS AssumeRole.",
            error_code=None,
            checked_at=utcnow_iso(),
        )
    except ConnectionAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except AwsConnectionRequiredError as exc:
        return AccountConnectionStatus(
            connected=False,
            credential_source="No Active Customer AWS Connection",
            region=region or settings.aws_region,
            message=exc.message,
            error_code=exc.code,
            checked_at=utcnow_iso(),
        )


@router.get("/account/status", response_model=AccountConnectionStatus)
def account_status(
    region: Optional[str] = Query(default=None),
    connection_id: Optional[int] = Query(default=None),
    demo: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return _build_account_status(db=db, current_user=current_user, region=region, connection_id=connection_id, demo=demo)


@router.get("/account/settings", response_model=SettingsOut)
def get_account_settings(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    settings = get_settings()
    region = settings.aws_region
    budget = settings.monthly_budget_usd
    try:
        conn = get_active_customer_connection(db, current_user)
        region = conn.region
        budget = conn.monthly_budget_usd
    except Exception:
        pass

    return SettingsOut(
        aws_region=region,
        aws_profile="Cross-Account STS AssumeRole",
        monthly_budget_usd=budget,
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
    try:
        conn = get_active_customer_connection(db, current_user)
    except AwsConnectionRequiredError as exc:
        raise HTTPException(status_code=400, detail=exc.message)

    if body.aws_region is not None:
        conn.region = body.aws_region.strip()
        clear_tenant_cache(db, current_user.id, conn.id, suffix_prefix="discovery:")
        clear_tenant_cache(db, current_user.id, conn.id, suffix_prefix="cw:")

    if body.monthly_budget_usd is not None:
        conn.monthly_budget_usd = body.monthly_budget_usd

    db.add(
        AuditLog(
            user_id=current_user.id,
            aws_connection_id=conn.id,
            actor=current_user.email or current_user.username,
            action="update_settings",
            status="success",
            detail=f"Updated connection {conn.id} settings (region={body.aws_region}, budget={body.monthly_budget_usd})",
        )
    )
    db.commit()
    return get_account_settings(db=db, current_user=current_user)


@router.get("/overview")
def get_overview(
    force_refresh: bool = Query(default=False),
    connection_id: Optional[int] = Query(default=None),
    demo: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Aggregate tenant-isolated overview metrics (or isolated Demo Data if demo=true)."""
    if demo:
        return demo_service.get_demo_overview()

    conn_status = _build_account_status(db=db, current_user=current_user, connection_id=connection_id, demo=False)
    region = conn_status.region

    if not conn_status.connected:
        unavail_msg = conn_status.message
        unavail_code = conn_status.error_code
        unavail_service = {"status": "unavailable", "message": unavail_msg, "error_code": unavail_code}
        return {
            "retrieved_at": utcnow_iso(),
            "region": region,
            "is_demo": False,
            "connection": conn_status.model_dump(),
            "counts": {
                "total_discovered": None,
                "ec2_total": None,
                "ec2_running": None,
                "s3_buckets": None,
                "ebs_volumes": None,
                "rds_databases": None,
                "lambda_functions": None,
            },
            "service_statuses": {k: unavail_service for k in ("ec2", "s3", "ebs", "rds", "lambda")},
            "costs": {
                "status": "unavailable",
                "data_origin": "unavailable",
                "is_demo": False,
                "granularity": "MONTHLY",
                "start_date": "",
                "end_date": "",
                "currency": "USD",
                "cost_type_label": "Actual AWS Billed Cost (Unblended)",
                "retrieved_at": utcnow_iso(),
                "message": unavail_msg,
                "error_code": unavail_code,
                "trends": [],
                "by_service": [],
                "by_region": [],
            },
            "utilization_snapshot": [],
            "recommendations": {
                "status": "unavailable",
                "message": unavail_msg,
                "error_code": unavail_code,
                "count": 0,
                "total_estimated_monthly_savings_usd": None,
                "recent": [],
            },
        }

    try:
        ec2 = discover_ec2(db, current_user, region=region, connection_id=conn_status.connection_id, force_refresh=force_refresh)
        s3 = discover_s3(db, current_user, region=region, connection_id=conn_status.connection_id, force_refresh=force_refresh)
        ebs = discover_ebs(db, current_user, region=region, connection_id=conn_status.connection_id, force_refresh=force_refresh)
        rds = discover_rds(db, current_user, region=region, connection_id=conn_status.connection_id, force_refresh=force_refresh)
        lam = discover_lambda(db, current_user, region=region, connection_id=conn_status.connection_id, force_refresh=force_refresh)
        costs = get_cost_analysis(db, current_user, granularity="MONTHLY", connection_id=conn_status.connection_id, force_refresh=False)
        recs = generate_recommendations(
            db,
            current_user,
            region=region,
            connection_id=conn_status.connection_id,
            force_refresh=False,
            prefetched={"ec2": ec2, "s3": s3, "ebs": ebs, "rds": rds, "lambda": lam},
        )
    except ConnectionAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))

    def _count_or_none(env):
        return env.count if env.status in {"ok", "empty"} else None

    ec2_count = _count_or_none(ec2)
    running_ec2 = sum(1 for i in ec2.items if i.get("state") == "running") if ec2.status in {"ok", "empty"} else None
    s3_count = _count_or_none(s3)
    ebs_count = _count_or_none(ebs)
    rds_count = _count_or_none(rds)
    lambda_count = _count_or_none(lam)

    known_counts = [c for c in (ec2_count, s3_count, ebs_count, rds_count, lambda_count) if c is not None]
    total_discovered = sum(known_counts) if len(known_counts) == 5 else None

    cpu_points = [
        {"name": i.get("name") or i["instance_id"], "cpu_avg": i["cpu_utilization_avg"]}
        for i in ec2.items
        if i.get("cpu_utilization_avg") is not None
    ]

    return {
        "retrieved_at": utcnow_iso(),
        "region": region,
        "is_demo": False,
        "connection": conn_status.model_dump(),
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
