"""Pydantic schemas for Architecture Cost Twin."""

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


ArchServiceType = Literal["ec2", "s3", "rds", "lambda", "ebs", "alb", "cloudfront"]


class ArchComponentIn(BaseModel):
    node_key: str = Field(..., min_length=1, max_length=64)
    service_type: ArchServiceType
    label: str = Field(..., min_length=1, max_length=128)
    region: str = Field(default="ap-south-1", min_length=2, max_length=32)
    pos_x: float = Field(default=80.0, ge=0, le=4000)
    pos_y: float = Field(default=80.0, ge=0, le=4000)
    config: Dict[str, Any] = Field(default_factory=dict)


class ArchConnectionIn(BaseModel):
    source_node_key: str = Field(..., min_length=1, max_length=64)
    target_node_key: str = Field(..., min_length=1, max_length=64)
    relationship_label: str = Field(default="routes_to", min_length=1, max_length=64)


class ArchProjectCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    description: str = Field(default="", max_length=1000)
    region: str = Field(default="ap-south-1", min_length=2, max_length=32)
    aws_connection_id: Optional[int] = None
    components: List[ArchComponentIn] = Field(default_factory=list)
    connections: List[ArchConnectionIn] = Field(default_factory=list)


class ArchProjectUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    description: Optional[str] = Field(default=None, max_length=1000)
    region: Optional[str] = Field(default=None, min_length=2, max_length=32)
    aws_connection_id: Optional[int] = None
    components: Optional[List[ArchComponentIn]] = None
    connections: Optional[List[ArchConnectionIn]] = None


class ArchComponentOut(ArchComponentIn):
    id: Optional[int] = None


class ArchConnectionOut(ArchConnectionIn):
    id: Optional[int] = None


class ComponentCostLineOut(BaseModel):
    node_key: str
    label: str
    service_type: ArchServiceType
    region: str
    compute_usd: float = 0.0
    storage_usd: float = 0.0
    requests_usd: float = 0.0
    data_transfer_usd: float = 0.0
    monthly_total_usd: float
    annual_total_usd: float
    pricing_source: str  # aws_pricing_api | fallback_estimate
    pricing_last_updated: str
    assumptions: List[str] = Field(default_factory=list)


class ArchitectureSuggestionOut(BaseModel):
    suggestion_id: str
    node_key: str
    service_type: str
    title: str
    current_config: str
    suggested_config: str
    estimated_monthly_delta_usd: float
    potential_savings_pct: float
    trade_offs: str
    confidence: str
    assumptions: List[str] = Field(default_factory=list)


class ArchitectureEstimateResponse(BaseModel):
    project_id: Optional[int] = None
    cost_classification: str = "Estimated Planned Cost (Not Actual AWS Billing)"
    currency: str = "USD"
    total_estimated_monthly_usd: float
    total_estimated_annual_usd: float
    pricing_source: str  # aws_pricing_api | fallback_estimate | mixed
    pricing_last_updated: str
    breakdown: List[ComponentCostLineOut] = Field(default_factory=list)
    assumptions: List[str] = Field(default_factory=list)
    suggestions: List[ArchitectureSuggestionOut] = Field(default_factory=list)


class ArchProjectSummaryOut(BaseModel):
    id: int
    name: str
    description: str
    region: str
    aws_connection_id: Optional[int] = None
    status: str
    component_count: int
    connection_count: int
    last_estimated_monthly_usd: Optional[float] = None
    created_at: str
    updated_at: str


class ArchProjectDetailOut(BaseModel):
    id: int
    name: str
    description: str
    region: str
    aws_connection_id: Optional[int] = None
    status: str
    components: List[ArchComponentOut] = Field(default_factory=list)
    connections: List[ArchConnectionOut] = Field(default_factory=list)
    latest_estimate: Optional[ArchitectureEstimateResponse] = None
    created_at: str
    updated_at: str


class ArchEstimateRequest(BaseModel):
    project_name: Optional[str] = None
    region: str = "ap-south-1"
    components: List[ArchComponentIn] = Field(default_factory=list)


class ArchCompareConfigsRequest(BaseModel):
    baseline_name: str = "Configuration A"
    baseline_components: List[ArchComponentIn] = Field(default_factory=list)
    candidate_name: str = "Configuration B"
    candidate_components: List[ArchComponentIn] = Field(default_factory=list)


class ArchCompareConfigsResponse(BaseModel):
    baseline_name: str
    candidate_name: str
    baseline_monthly_usd: float
    candidate_monthly_usd: float
    monthly_difference_usd: float
    percentage_change: float
    baseline_estimate: ArchitectureEstimateResponse
    candidate_estimate: ArchitectureEstimateResponse


class ServiceComparisonRowOut(BaseModel):
    service_group: str
    aws_cost_explorer_service: str
    planned_monthly_usd: float
    actual_billed_usd: Optional[float] = None
    difference_usd: Optional[float] = None
    deviation_pct: Optional[float] = None
    note: str = ""


class PlannedVsActualRequest(BaseModel):
    connection_id: Optional[int] = None
    billing_period_start: Optional[str] = None
    billing_period_end: Optional[str] = None
    demo: bool = False


class PlannedVsActualResponse(BaseModel):
    project_id: int
    project_name: str
    status: str
    data_origin: str
    cost_scope_notice: str = (
        "Cost Explorer provides service-level aggregated billing, not exact per-resource billing unless tags/allocation are configured."
    )
    billing_period_start: str
    billing_period_end: str
    currency: str = "USD"
    planned_monthly_usd: float
    actual_billed_usd: Optional[float] = None
    forecast_monthly_usd: Optional[float] = None
    difference_usd: Optional[float] = None
    deviation_pct: Optional[float] = None
    service_comparisons: List[ServiceComparisonRowOut] = Field(default_factory=list)
    explanation: str
    retrieved_at: str


class ArchServiceTemplateOut(BaseModel):
    service_type: ArchServiceType
    display_name: str
    category: str
    description: str
    default_config: Dict[str, Any]
    fields: List[Dict[str, Any]]


class ArchCatalogResponse(BaseModel):
    regions: List[str]
    services: List[ArchServiceTemplateOut]
    pricing_note: str
