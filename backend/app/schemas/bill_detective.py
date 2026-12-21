"""Pydantic schemas for Bill Detective AI."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.schemas.costs import CostTrendPoint, RegionCostBreakdown, ServiceCostBreakdown


class ServiceCostDeltaOut(BaseModel):
    service: str
    previous_month_usd: float
    current_month_usd: float
    delta_usd: float
    pct_change: Optional[float] = None


class BillingOverviewOut(BaseModel):
    status: str
    data_origin: str
    is_demo: bool = False
    is_incomplete: bool = True
    incomplete_notice: str
    currency: str = "USD"
    current_month_spend_usd: Optional[float] = None
    previous_month_spend_usd: Optional[float] = None
    gross_current_month_spend_usd: Optional[float] = None
    credits_applied_current_month_usd: Optional[float] = None
    net_current_month_spend_usd: Optional[float] = None
    month_over_month_delta_usd: Optional[float] = None
    month_over_month_pct: Optional[float] = None
    forecasted_monthly_spend_usd: Optional[float] = None
    forecast_source: str = "unavailable"
    top_services: List[ServiceCostBreakdown] = Field(default_factory=list)
    by_region: List[RegionCostBreakdown] = Field(default_factory=list)
    daily_trend: List[CostTrendPoint] = Field(default_factory=list)
    largest_increases: List[ServiceCostDeltaOut] = Field(default_factory=list)
    retrieved_at: str
    message: str


class InvestigationRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000)
    connection_id: Optional[int] = None
    demo: bool = False


class EvidenceItemOut(BaseModel):
    label: str
    value: str
    source: str


class InvestigationResponseOut(BaseModel):
    id: Optional[int] = None
    question: str
    main_finding: str
    supporting_evidence: List[EvidenceItemOut] = Field(default_factory=list)
    relevant_services: List[str] = Field(default_factory=list)
    possible_causes: List[str] = Field(default_factory=list)
    recommended_actions: List[str] = Field(default_factory=list)
    confidence_level: str  # high | medium | low
    engine_mode: str = "deterministic_rules"
    data_origin: str
    data_status: str
    is_demo: bool = False
    created_at: str


class InvestigationHistoryItemOut(InvestigationResponseOut):
    id: int
