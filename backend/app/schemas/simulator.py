"""What-if Cost Simulator schemas."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class SimulationRequest(BaseModel):
    service: str = Field(..., pattern="^(ec2|ebs|s3|rds|lambda)$")
    region: str = "ap-south-1"
    # Current configuration
    current_instance_type: Optional[str] = "t3.small"
    current_storage_gb: float = Field(default=20.0, ge=0)
    current_storage_type: Optional[str] = "gp3"
    current_count: int = Field(default=1, ge=0, le=500)
    current_hours_per_month: float = Field(default=730.0, ge=0, le=744)
    # Proposed configuration
    proposed_instance_type: Optional[str] = "t3.micro"
    proposed_storage_gb: float = Field(default=20.0, ge=0)
    proposed_storage_type: Optional[str] = "gp3"
    proposed_count: int = Field(default=1, ge=0, le=500)
    proposed_hours_per_month: float = Field(default=730.0, ge=0, le=744)
    # Lambda / S3 optional usage fields
    monthly_requests: float = Field(default=1_000_000, ge=0)
    avg_duration_ms: float = Field(default=200, ge=1)
    current_memory_mb: int = Field(default=512, ge=128, le=10240)
    proposed_memory_mb: int = Field(default=256, ge=128, le=10240)


class SimulationResponse(BaseModel):
    service: str
    region: str
    currency: str = "USD"
    cost_label: str = "Simulated Monthly Cost Estimate"
    pricing_source: str  # "aws_pricing_api" | "approximated_reference"
    current_estimated_monthly_usd: float
    proposed_estimated_monthly_usd: float
    monthly_difference_usd: float
    estimated_savings_pct: float
    assumptions: List[str] = Field(default_factory=list)
    breakdown: Dict[str, Any] = Field(default_factory=dict)


class SimulatorCatalogResponse(BaseModel):
    regions: List[str]
    ec2_instance_types: List[str]
    ebs_volume_types: List[str]
    rds_instance_classes: List[str]
    s3_storage_classes: List[str]
