"""AWS Budgets routes."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.database import get_db
from app.db.models import User
from app.schemas.budgets import BudgetsResponse
from app.services.budget_service import get_budgets_status


router = APIRouter(prefix="/budgets", tags=["budgets"])


@router.get("", response_model=BudgetsResponse)
def read_budgets(
    force_refresh: bool = Query(default=False),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return get_budgets_status(db=db, force_refresh=force_refresh)
