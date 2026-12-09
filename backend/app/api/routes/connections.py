"""Cross-account AWS connection onboarding, verification, listing, and disconnection routes."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.database import get_db
from app.db.models import AWSConnection, User
from app.schemas.aws import (
    ConnectionSummaryOut,
    OnboardingStartRequest,
    OnboardingStartResponse,
    OnboardingVerifyRequest,
)
from app.services import connection_service


router = APIRouter(prefix="/connections", tags=["aws-connections"])


def _to_summary(conn: AWSConnection) -> ConnectionSummaryOut:
    return ConnectionSummaryOut(
        id=conn.id,
        aws_account_id_masked=connection_service.mask_account_id(conn.aws_account_id),
        region=conn.region,
        monthly_budget_usd=conn.monthly_budget_usd,
        connection_status=conn.connection_status,
        last_error=conn.last_error,
        connected_at=conn.connected_at.isoformat() if conn.connected_at else None,
        last_verified_at=conn.last_verified_at.isoformat() if conn.last_verified_at else None,
        last_synced_at=conn.last_synced_at.isoformat() if conn.last_synced_at else None,
    )


@router.get("", response_model=list[ConnectionSummaryOut])
def list_my_connections(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        db.query(AWSConnection)
        .filter(AWSConnection.user_id == current_user.id)
        .order_by(AWSConnection.id.desc())
        .all()
    )
    return [_to_summary(r) for r in rows]


@router.post("/onboarding/start", response_model=OnboardingStartResponse)
def start_aws_onboarding(
    body: OnboardingStartRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        payload = connection_service.start_onboarding(
            db=db,
            user=current_user,
            claimed_account_id=body.aws_account_id,
            region=body.region,
        )
        return OnboardingStartResponse(**payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/onboarding/verify", response_model=ConnectionSummaryOut)
def verify_aws_onboarding(
    body: OnboardingVerifyRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        conn = connection_service.verify_and_connect(
            db=db,
            user=current_user,
            connection_id=body.connection_id,
            role_arn=body.role_arn,
            claimed_account_id=body.aws_account_id,
            region=body.region,
        )
        return _to_summary(conn)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{connection_id}/verify", response_model=ConnectionSummaryOut)
def reverify_connection(
    connection_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        conn = connection_service.verify_existing_connection(db=db, user=current_user, connection_id=connection_id)
        return _to_summary(conn)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{connection_id}/disconnect")
def disconnect_aws_connection(
    connection_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return connection_service.disconnect_connection(db=db, user=current_user, connection_id=connection_id)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
