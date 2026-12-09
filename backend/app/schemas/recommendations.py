"""Optimization recommendation schemas."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.schemas.aws import DataOrigin, DataStatus


class RecommendationOut(BaseModel):
    rec_key: str
    resource_id: str
    resource_type: str
    reason: str
    supporting_metrics: Dict[str, Any] = Field(default_factory=dict)
    observation_period: str
    current_configuration: str
    suggested_action: str
    estimated_monthly_savings_usd: Optional[float] = None
    savings_note: str = ""
    confidence_level: str
    risk_level: str
    console_action_hint: str


class RecommendationsResponse(BaseModel):
    status: DataStatus
    data_origin: DataOrigin
    region: str
    retrieved_at: Optional[str] = None
    message: str
    error_code: Optional[str] = None
    total_estimated_monthly_savings_usd: Optional[float] = None
    count: int = 0
    items: List[RecommendationOut] = Field(default_factory=list)
