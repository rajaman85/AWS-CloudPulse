"""AWS Cost Explorer schemas."""

from typing import List, Optional
from pydantic import BaseModel, Field

from app.schemas.aws import DataOrigin, DataStatus


class CostTrendPoint(BaseModel):
    period_start: str
    period_end: str
    amount: float
    gross_amount: Optional[float] = None
    credit_amount: Optional[float] = None
    net_amount: Optional[float] = None
    currency: str = "USD"
    cost_type: str = "actual_billed"


class ServiceCostBreakdown(BaseModel):
    service: str
    amount: float
    gross_amount: Optional[float] = None
    credit_amount: Optional[float] = None
    net_amount: Optional[float] = None
    currency: str = "USD"
    percentage: float = 0.0
    cost_type: str = "actual_billed"


class RegionCostBreakdown(BaseModel):
    region: str
    amount: float
    gross_amount: Optional[float] = None
    credit_amount: Optional[float] = None
    net_amount: Optional[float] = None
    currency: str = "USD"
    percentage: float = 0.0
    cost_type: str = "actual_billed"


class CostAnalysisResponse(BaseModel):
    status: DataStatus
    data_origin: DataOrigin
    granularity: str
    start_date: str
    end_date: str
    currency: str = "USD"
    cost_type_label: str = "Actual AWS Usage & Net Billed Cost"
    current_month_spend: Optional[float] = None
    previous_month_spend: Optional[float] = None
    gross_current_month_spend: Optional[float] = None
    gross_previous_month_spend: Optional[float] = None
    credits_applied_current_month: Optional[float] = None
    credits_applied_previous_month: Optional[float] = None
    net_current_month_spend: Optional[float] = None
    net_previous_month_spend: Optional[float] = None
    month_over_month_delta: Optional[float] = None
    month_over_month_pct: Optional[float] = None
    total_period_spend: Optional[float] = None
    gross_period_spend: Optional[float] = None
    credits_applied_period: Optional[float] = None
    net_period_spend: Optional[float] = None
    retrieved_at: Optional[str] = None
    message: str
    error_code: Optional[str] = None
    cache_note: Optional[str] = None
    trends: List[CostTrendPoint] = Field(default_factory=list)
    by_service: List[ServiceCostBreakdown] = Field(default_factory=list)
    by_region: List[RegionCostBreakdown] = Field(default_factory=list)
