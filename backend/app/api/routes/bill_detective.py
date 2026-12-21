"""Bill Detective AI API routes (tenant-isolated + Demo Mode support)."""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.database import get_db
from app.db.models import User
from app.schemas.bill_detective import (
    BillingOverviewOut,
    InvestigationHistoryItemOut,
    InvestigationRequest,
    InvestigationResponseOut,
)
from app.services.aws_client import ConnectionAccessDeniedError
from app.services.bill_detective_service import (
    delete_investigation,
    get_billing_overview,
    investigate_billing_question,
    list_investigation_history,
)


router = APIRouter(prefix="/bill-detective", tags=["bill-detective"])


@router.get("/overview", response_model=BillingOverviewOut)
def read_billing_overview(
    connection_id: Optional[int] = Query(default=None),
    demo: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return get_billing_overview(db=db, user=current_user, connection_id=connection_id, demo=demo)
    except ConnectionAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.post("/investigate", response_model=InvestigationResponseOut)
def run_billing_investigation(
    body: InvestigationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return investigate_billing_question(
            db=db,
            user=current_user,
            question=body.question,
            connection_id=body.connection_id,
            demo=body.demo,
        )
    except ConnectionAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.get("/history", response_model=List[InvestigationHistoryItemOut])
def read_investigation_history(
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return list_investigation_history(db=db, user=current_user, limit=limit)


@router.delete("/history/{investigation_id}")
def remove_investigation_history(
    investigation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        delete_investigation(db=db, user=current_user, investigation_id=investigation_id)
        return {"deleted": True, "id": investigation_id}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ConnectionAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
