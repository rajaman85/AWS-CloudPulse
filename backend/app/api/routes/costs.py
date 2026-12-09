"""AWS Cost Explorer routes."""

from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.database import get_db
from app.db.models import User
from app.schemas.costs import CostAnalysisResponse
from app.services.cost_explorer_service import get_cost_analysis


router = APIRouter(prefix="/costs", tags=["costs"])


@router.get("/analysis", response_model=CostAnalysisResponse)
def read_cost_analysis(
    granularity: str = Query(default="MONTHLY", pattern="^(MONTHLY|DAILY)$"),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    service: Optional[str] = Query(default=None),
    region: Optional[str] = Query(default=None),
    force_refresh: bool = Query(default=False),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return get_cost_analysis(
        db=db,
        granularity=granularity,
        start_date=start_date,
        end_date=end_date,
        service_filter=service,
        region_filter=region,
        force_refresh=force_refresh,
    )
