"""CloudWatch metrics routes."""

from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.database import get_db
from app.db.models import User
from app.schemas.metrics import ResourceMetricsResponse
from app.services.cloudwatch_service import get_resource_metrics


router = APIRouter(prefix="/metrics", tags=["metrics"])


@router.get("/{resource_type}/{resource_id}", response_model=ResourceMetricsResponse)
def read_resource_metrics(
    resource_type: str,
    resource_id: str,
    time_range: str = Query(default="24h", pattern="^(1h|24h|7d|30d)$"),
    region: Optional[str] = Query(default=None),
    force_refresh: bool = Query(default=False),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return get_resource_metrics(
        db=db,
        resource_type=resource_type.lower(),
        resource_id=resource_id,
        time_range=time_range,
        region=region,
        force_refresh=force_refresh,
    )
