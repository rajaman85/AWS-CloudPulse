"""CloudWatch metrics schemas."""

from typing import List, Optional
from pydantic import BaseModel, Field

from app.schemas.aws import DataOrigin, DataStatus


class MetricPoint(BaseModel):
    timestamp: str
    value: Optional[float] = None


class MetricSeries(BaseModel):
    metric_name: str
    label: str
    unit: str
    stat: str
    available: bool
    note: Optional[str] = None
    latest_value: Optional[float] = None
    average_value: Optional[float] = None
    max_value: Optional[float] = None
    datapoints: List[MetricPoint] = Field(default_factory=list)


class ResourceMetricsResponse(BaseModel):
    status: DataStatus
    data_origin: DataOrigin
    resource_type: str
    resource_id: str
    region: str
    time_range: str
    retrieved_at: Optional[str] = None
    message: str
    error_code: Optional[str] = None
    limitations: List[str] = Field(default_factory=list)
    series: List[MetricSeries] = Field(default_factory=list)
