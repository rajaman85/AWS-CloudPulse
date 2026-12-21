"""Tenant-isolated AWS Budgets & Smart Budget Guardian routes (plus Demo Mode support)."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.database import get_db
from app.db.models import User
from app.schemas.budgets import (
    BudgetsResponse,
    GuardianBudgetCreate,
    GuardianBudgetUpdate,
    GuardianOverviewResponse,
    NotificationFeedOut,
    NotificationOut,
)
from app.services import demo_service
from app.services.aws_client import ConnectionAccessDeniedError
from app.services.budget_guardian_service import (
    create_guardian_budget,
    delete_guardian_budget,
    get_guardian_overview,
    list_notifications,
    mark_all_notifications_read,
    mark_notification_read,
    update_guardian_budget,
)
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


@router.get("/guardian", response_model=GuardianOverviewResponse)
def read_guardian_overview(
    demo: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return get_guardian_overview(db=db, user=current_user, demo=demo)
    except ConnectionAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.post("/guardian", status_code=201)
def create_budget_rule(
    body: GuardianBudgetCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        b = create_guardian_budget(db=db, user=current_user, body=body)
        return {"id": b.id, "name": b.name, "monthly_limit_usd": b.monthly_limit_usd}
    except ConnectionAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.put("/guardian/{budget_id}")
def update_budget_rule(
    budget_id: int,
    body: GuardianBudgetUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        b = update_guardian_budget(db=db, user=current_user, budget_id=budget_id, body=body)
        return {"id": b.id, "name": b.name, "monthly_limit_usd": b.monthly_limit_usd, "is_active": b.is_active}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ConnectionAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.delete("/guardian/{budget_id}")
def delete_budget_rule(
    budget_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        delete_guardian_budget(db=db, user=current_user, budget_id=budget_id)
        return {"deleted": True, "id": budget_id}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ConnectionAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.get("/notifications", response_model=NotificationFeedOut)
def read_notifications(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return list_notifications(db=db, user=current_user, limit=limit)


@router.post("/notifications/{notification_id}/read", response_model=NotificationOut)
def read_single_notification(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return mark_notification_read(db=db, user=current_user, notification_id=notification_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ConnectionAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.post("/notifications/read-all")
def read_all_notifications(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    count = mark_all_notifications_read(db=db, user=current_user)
    return {"marked_read": count}
