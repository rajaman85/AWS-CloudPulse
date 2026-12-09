"""Tenant-isolated AWS Budgets routes (plus Demo Mode support)."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.database import get_db
from app.db.models import User
from app.schemas.budgets import BudgetsResponse
from app.services import demo_service
from app.services.aws_client import ConnectionAccessDeniedError
from app.services.budget_service import get_budgets_status


router = APIRouter(prefix="/budgets", tags=["budgets"])


@router.get("", response_model=BudgetsResponse)
def read_budgets(
    connection_id: Optional[int] = Query(default=None),
    force_refresh: bool = Query(default=False),
    demo: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if demo:
        return BudgetsResponse(**demo_service.get_demo_budgets())
    try:
        return get_budgets_status(
            db=db,
            user=current_user,
            connection_id=connection_id,
            force_refresh=force_refresh,
        )
    except ConnectionAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
