"""Budgets and alerts schemas."""

from typing import List, Optional
from pydantic import BaseModel, Field

from app.schemas.aws import DataOrigin, DataStatus


class BudgetAlertThreshold(BaseModel):
    threshold_pct: float
    notification_type: str = "ACTUAL"
    threshold_usd: Optional[float] = None
    triggered: bool = False


class BudgetItemOut(BaseModel):
    budget_name: str
    budget_type: str
    time_unit: str
    limit_amount_usd: float
    actual_spend_usd: Optional[float] = None
    forecasted_spend_usd: Optional[float] = None
    utilization_pct: Optional[float] = None
    remaining_usd: Optional[float] = None
    alerts: List[BudgetAlertThreshold] = Field(default_factory=list)


class BudgetsResponse(BaseModel):
    status: DataStatus
    data_origin: DataOrigin
    configured_target_budget_usd: float
    actual_month_spend_usd: Optional[float] = None
    retrieved_at: Optional[str] = None
    message: str
    error_code: Optional[str] = None
    important_notice: str = (
        "AWS Budgets provide cost alerting only and do not automatically stop resources or prevent charges."
    )
    budgets: List[BudgetItemOut] = Field(default_factory=list)
