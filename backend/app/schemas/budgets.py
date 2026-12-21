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


# ---------------------------------------------------------------------------
# Smart Budget Guardian (V3) Schemas
# ---------------------------------------------------------------------------


class GuardianThresholdIn(BaseModel):
    threshold_pct: float = Field(..., ge=1.0, le=500.0)
    metric_type: str = Field(default="ACTUAL", pattern="^(ACTUAL|FORECASTED)$")
    is_enabled: bool = True


class GuardianBudgetCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=128)
    monthly_limit_usd: float = Field(..., gt=0.0, le=1_000_000.0)
    aws_connection_id: Optional[int] = None
    email_alerts_enabled: bool = True
    in_app_alerts_enabled: bool = True
    thresholds: List[GuardianThresholdIn] = Field(
        default_factory=lambda: [
            GuardianThresholdIn(threshold_pct=50.0, metric_type="ACTUAL"),
            GuardianThresholdIn(threshold_pct=80.0, metric_type="ACTUAL"),
            GuardianThresholdIn(threshold_pct=100.0, metric_type="ACTUAL"),
        ]
    )


class GuardianBudgetUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=128)
    monthly_limit_usd: Optional[float] = Field(default=None, gt=0.0, le=1_000_000.0)
    aws_connection_id: Optional[int] = None
    email_alerts_enabled: Optional[bool] = None
    in_app_alerts_enabled: Optional[bool] = None
    is_active: Optional[bool] = None
    thresholds: Optional[List[GuardianThresholdIn]] = None


class GuardianThresholdStatusOut(BaseModel):
    id: Optional[int] = None
    threshold_pct: float
    metric_type: str
    threshold_usd: float
    is_enabled: bool = True
    triggered: bool = False


class GuardianAlertWarningOut(BaseModel):
    category: str
    severity: str
    title: str
    message: str


class DailyForecastPointOut(BaseModel):
    day: str
    actual_cumulative_usd: Optional[float] = None
    projected_cumulative_usd: Optional[float] = None
    budget_limit_usd: float


class GuardianBudgetMonitoringOut(BaseModel):
    id: int
    name: str
    aws_connection_id: Optional[int] = None
    aws_account_label: str = "Primary Connected Account"
    monthly_limit_usd: float
    currency: str = "USD"
    email_alerts_enabled: bool
    in_app_alerts_enabled: bool
    is_active: bool
    amount_spent_usd: Optional[float] = None
    remaining_budget_usd: Optional[float] = None
    percentage_consumed: Optional[float] = None
    days_elapsed: int
    days_remaining_in_period: int
    days_in_period: int
    average_daily_spending_usd: Optional[float] = None
    forecasted_eom_spend_usd: Optional[float] = None
    forecast_method: str
    forecast_explanation: str
    data_origin: str
    data_status: str
    is_incomplete: bool = True
    thresholds: List[GuardianThresholdStatusOut] = Field(default_factory=list)
    warnings: List[GuardianAlertWarningOut] = Field(default_factory=list)
    forecast_series: List[DailyForecastPointOut] = Field(default_factory=list)
    created_at: str
    updated_at: str


class GuardianOverviewResponse(BaseModel):
    status: str
    data_origin: str
    is_demo: bool = False
    is_incomplete: bool = True
    incomplete_notice: str
    important_notice: str = (
        "Smart Budget Guardian provides transparent spending tracking, linear/rolling-average projections, and alerting only. It does not automatically stop AWS resources."
    )
    budgets: List[GuardianBudgetMonitoringOut] = Field(default_factory=list)
    unread_notifications: int = 0
    email_delivery_status: str = "in_app_only"


class NotificationOut(BaseModel):
    id: int
    budget_id: Optional[int] = None
    aws_connection_id: Optional[int] = None
    category: str
    severity: str
    title: str
    message: str
    is_read: bool
    created_at: str


class NotificationFeedOut(BaseModel):
    unread_count: int
    items: List[NotificationOut] = Field(default_factory=list)
