"""AWS resource discovery and account status schemas."""

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


DataStatus = Literal["ok", "empty", "unavailable", "error"]
DataOrigin = Literal["aws_live", "aws_cached", "unavailable"]


class Ec2InstanceOut(BaseModel):
    instance_id: str
    name: str = ""
    instance_type: str
    state: str
    availability_zone: str
    region: str
    launch_time: Optional[str] = None
    public_ip: Optional[str] = None
    private_ip: Optional[str] = None
    cpu_utilization_avg: Optional[float] = None
    cpu_note: Optional[str] = None


class S3BucketOut(BaseModel):
    bucket_name: str
    region: str
    creation_date: Optional[str] = None
    storage_bytes: Optional[int] = None
    object_count: Optional[int] = None
    storage_note: str = ""
    versioning_status: Optional[str] = None
    encryption_enabled: Optional[bool] = None
    public_access_blocked: Optional[bool] = None


class EbsVolumeOut(BaseModel):
    volume_id: str
    volume_type: str
    size_gb: int
    state: str
    availability_zone: str
    region: str
    encrypted: bool = False
    attached_instance_id: Optional[str] = None
    attachment_state: Optional[str] = None
    snapshot_count: int = 0
    latest_snapshot_id: Optional[str] = None


class RdsInstanceOut(BaseModel):
    db_identifier: str
    engine: str
    engine_version: Optional[str] = None
    instance_class: str
    status: str
    allocated_storage_gb: Optional[int] = None
    storage_type: Optional[str] = None
    multi_az: bool = False
    region: str


class LambdaFunctionOut(BaseModel):
    function_name: str
    runtime: Optional[str] = None
    memory_mb: Optional[int] = None
    timeout_seconds: Optional[int] = None
    last_modified: Optional[str] = None
    code_size_bytes: Optional[int] = None
    region: str


class ResourceEnvelope(BaseModel):
    status: DataStatus
    data_origin: DataOrigin
    region: str
    retrieved_at: Optional[str] = None
    message: str
    error_code: Optional[str] = None
    count: int = 0
    items: List[Any] = Field(default_factory=list)


class AccountConnectionStatus(BaseModel):
    connected: bool
    credential_source: str
    region: str
    account_id_masked: Optional[str] = None
    caller_arn_type: Optional[str] = None
    message: str
    error_code: Optional[str] = None
    checked_at: str


class SettingsOut(BaseModel):
    aws_region: str
    aws_profile: str
    monthly_budget_usd: float
    cost_explorer_cache_ttl_seconds: int
    discovery_cache_ttl_seconds: int
    cloudwatch_cache_ttl_seconds: int


class SettingsUpdateRequest(BaseModel):
    aws_region: Optional[str] = Field(default=None, min_length=4, max_length=32)
    monthly_budget_usd: Optional[float] = Field(default=None, gt=0, le=100000)
