"""Tenant-isolated AWS Cost Explorer routes (plus Demo Mode support)."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.database import get_db
from app.db.models import User
from app.schemas.costs import CostAnalysisResponse
from app.services import demo_service
from app.services.aws_client import ConnectionAccessDeniedError
from app.services.cost_explorer_service import get_cost_analysis


router = APIRouter(prefix="/costs", tags=["costs"])


@router.get("/analysis", response_model=CostAnalysisResponse)
def read_cost_analysis(
    granularity: str = Query(default="MONTHLY", pattern="^(MONTHLY|DAILY)$"),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    service: Optional[str] = Query(default=None),
    region: Optional[str] = Query(default=None),
    connection_id: Optional[int] = Query(default=None),
    force_refresh: bool = Query(default=False),
    demo: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if demo:
        return CostAnalysisResponse(**demo_service.get_demo_costs())
    try:
        return get_cost_analysis(
            db=db,
            user=current_user,
            granularity=granularity,
            start_date=start_date,
            end_date=end_date,
            service_filter=service,
            region_filter=region,
            connection_id=connection_id,
            force_refresh=force_refresh,
        )
    except ConnectionAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
