"""Tenant-isolated optimization recommendation routes (plus Demo Mode support)."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.database import get_db
from app.db.models import User
from app.schemas.recommendations import RecommendationsResponse
from app.services import demo_service
from app.services.aws_client import ConnectionAccessDeniedError
from app.services.recommendation_engine import generate_recommendations


router = APIRouter(prefix="/recommendations", tags=["recommendations"])


@router.get("", response_model=RecommendationsResponse)
def list_recommendations(
    region: Optional[str] = Query(default=None),
    connection_id: Optional[int] = Query(default=None),
    force_refresh: bool = Query(default=False),
    demo: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if demo:
        return RecommendationsResponse(**demo_service.get_demo_recommendations())
    try:
        return generate_recommendations(
            db=db,
            user=current_user,
            region=region,
            connection_id=connection_id,
            force_refresh=force_refresh,
        )
    except ConnectionAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
