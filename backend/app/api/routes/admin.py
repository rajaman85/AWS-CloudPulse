"""Administrator-only operational telemetry routes."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.db.database import get_db
from app.db.models import User
from app.services.admin_service import get_admin_dashboard_summary


router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/dashboard")
def read_admin_dashboard(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    return get_admin_dashboard_summary(db)
