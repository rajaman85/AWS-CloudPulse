"""AWS resource discovery routes."""

from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.database import get_db
from app.db.models import AuditLog, User
from app.schemas.aws import ResourceEnvelope
from app.services.discovery_service import (
    discover_ebs,
    discover_ec2,
    discover_lambda,
    discover_rds,
    discover_s3,
    refresh_all_resources,
)


router = APIRouter(prefix="/resources", tags=["resources"])


@router.get("/ec2", response_model=ResourceEnvelope)
def get_ec2_instances(
    region: Optional[str] = Query(default=None),
    force_refresh: bool = Query(default=False),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return discover_ec2(db, region=region, force_refresh=force_refresh)


@router.get("/s3", response_model=ResourceEnvelope)
def get_s3_buckets(
    region: Optional[str] = Query(default=None),
    force_refresh: bool = Query(default=False),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return discover_s3(db, region=region, force_refresh=force_refresh)


@router.get("/ebs", response_model=ResourceEnvelope)
def get_ebs_volumes(
    region: Optional[str] = Query(default=None),
    force_refresh: bool = Query(default=False),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return discover_ebs(db, region=region, force_refresh=force_refresh)


@router.get("/rds", response_model=ResourceEnvelope)
def get_rds_databases(
    region: Optional[str] = Query(default=None),
    force_refresh: bool = Query(default=False),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return discover_rds(db, region=region, force_refresh=force_refresh)


@router.get("/lambda", response_model=ResourceEnvelope)
def get_lambda_functions(
    region: Optional[str] = Query(default=None),
    force_refresh: bool = Query(default=False),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return discover_lambda(db, region=region, force_refresh=force_refresh)


@router.post("/refresh")
def manual_refresh_resources(
    region: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    results = refresh_all_resources(db, region=region)
    db.add(
        AuditLog(
            actor=current_user.username,
            action="manual_resource_refresh",
            status="success",
            detail=f"Refreshed EC2/S3/EBS/RDS/Lambda (region={region or 'active'})",
        )
    )
    db.commit()
    return {k: v.model_dump() for k, v in results.items()}
