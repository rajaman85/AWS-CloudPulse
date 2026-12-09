"""Tenant-isolated CloudWatch metrics routes (plus Demo Mode support)."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.database import get_db
from app.db.models import User
from app.schemas.metrics import ResourceMetricsResponse
from app.services import demo_service
from app.services.aws_client import ConnectionAccessDeniedError
from app.services.cloudwatch_service import get_resource_metrics


router = APIRouter(prefix="/metrics", tags=["metrics"])


@router.get("/{resource_type}/{resource_id}", response_model=ResourceMetricsResponse)
def read_resource_metrics(
    resource_type: str,
    resource_id: str,
    time_range: str = Query(default="24h", pattern="^(1h|24h|7d|30d)$"),
    region: Optional[str] = Query(default=None),
    connection_id: Optional[int] = Query(default=None),
    force_refresh: bool = Query(default=False),
    demo: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if demo:
        return ResourceMetricsResponse(**demo_service.get_demo_metrics(resource_type.lower(), resource_id, time_range))
    try:
        return get_resource_metrics(
            db=db,
            user=current_user,
            resource_type=resource_type.lower(),
            resource_id=resource_id,
            time_range=time_range,
            region=region,
            connection_id=connection_id,
            force_refresh=force_refresh,
        )
    except ConnectionAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
