"""Tenant-isolated AWS resource discovery routes (plus Demo Mode support)."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.database import get_db
from app.db.models import AuditLog, User
from app.schemas.aws import ResourceEnvelope
from app.services import demo_service
from app.services.aws_client import ConnectionAccessDeniedError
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
    connection_id: Optional[int] = Query(default=None),
    force_refresh: bool = Query(default=False),
    demo: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if demo:
        return ResourceEnvelope(**demo_service.get_demo_ec2())
    try:
        return discover_ec2(db, current_user, region=region, connection_id=connection_id, force_refresh=force_refresh)
    except ConnectionAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.get("/s3", response_model=ResourceEnvelope)
def get_s3_buckets(
    region: Optional[str] = Query(default=None),
    connection_id: Optional[int] = Query(default=None),
    force_refresh: bool = Query(default=False),
    demo: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if demo:
        return ResourceEnvelope(**demo_service.get_demo_s3())
    try:
        return discover_s3(db, current_user, region=region, connection_id=connection_id, force_refresh=force_refresh)
    except ConnectionAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.get("/ebs", response_model=ResourceEnvelope)
def get_ebs_volumes(
    region: Optional[str] = Query(default=None),
    connection_id: Optional[int] = Query(default=None),
    force_refresh: bool = Query(default=False),
    demo: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if demo:
        return ResourceEnvelope(**demo_service.get_demo_ebs())
    try:
        return discover_ebs(db, current_user, region=region, connection_id=connection_id, force_refresh=force_refresh)
    except ConnectionAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.get("/rds", response_model=ResourceEnvelope)
def get_rds_databases(
    region: Optional[str] = Query(default=None),
    connection_id: Optional[int] = Query(default=None),
    force_refresh: bool = Query(default=False),
    demo: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if demo:
        return ResourceEnvelope(**demo_service.get_demo_rds())
    try:
        return discover_rds(db, current_user, region=region, connection_id=connection_id, force_refresh=force_refresh)
    except ConnectionAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.get("/lambda", response_model=ResourceEnvelope)
def get_lambda_functions(
    region: Optional[str] = Query(default=None),
    connection_id: Optional[int] = Query(default=None),
    force_refresh: bool = Query(default=False),
    demo: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if demo:
        return ResourceEnvelope(**demo_service.get_demo_lambda())
    try:
        return discover_lambda(db, current_user, region=region, connection_id=connection_id, force_refresh=force_refresh)
    except ConnectionAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.post("/refresh")
def manual_refresh_resources(
    region: Optional[str] = Query(default=None),
    connection_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        results = refresh_all_resources(db, current_user, region=region, connection_id=connection_id)
    except ConnectionAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))

    db.add(
        AuditLog(
            user_id=current_user.id,
            aws_connection_id=connection_id,
            actor=current_user.email or current_user.username,
            action="manual_resource_refresh",
            status="success",
            detail=f"Refreshed tenant resources (region={region or 'active'})",
        )
    )
    db.commit()
    return {k: v.model_dump() for k, v in results.items()}
