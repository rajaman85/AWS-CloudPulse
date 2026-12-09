"""AWS resource discovery, cross-account connections, and account status schemas."""

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


DataStatus = Literal["ok", "empty", "unavailable", "error"]
DataOrigin = Literal["aws_live", "aws_cached", "demo", "unavailable"]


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
    is_demo: bool = False
    region: str
    retrieved_at: Optional[str] = None
    message: str
    error_code: Optional[str] = None
    count: int = 0
    items: List[Any] = Field(default_factory=list)


class AccountConnectionStatus(BaseModel):
    connected: bool
    connection_id: Optional[int] = None
    credential_source: str
    region: str
    account_id_masked: Optional[str] = None
    caller_arn_type: Optional[str] = None
    connection_status: Optional[str] = None
    connected_at: Optional[str] = None
    last_verified_at: Optional[str] = None
    last_synced_at: Optional[str] = None
    message: str
    error_code: Optional[str] = None
    checked_at: str


class OnboardingStartRequest(BaseModel):
    aws_account_id: str = Field(..., min_length=12, max_length=12, pattern=r"^\d{12}$")
    region: str = Field(default="ap-south-1", min_length=4, max_length=32)


class OnboardingStartResponse(BaseModel):
    connection_id: int
    aws_account_id_masked: str
    region: str
    external_id: str
    platform_role_arn: str
    recommended_role_name: str
    cloudformation_quick_create_url: str
    cloudformation_template_yaml: str


class OnboardingVerifyRequest(BaseModel):
    connection_id: int
    aws_account_id: str = Field(..., min_length=12, max_length=12, pattern=r"^\d{12}$")
    role_arn: str = Field(..., min_length=20, max_length=255)
    region: Optional[str] = Field(default=None, min_length=4, max_length=32)


class ConnectionSummaryOut(BaseModel):
    id: int
    aws_account_id_masked: str
    region: str
    monthly_budget_usd: float
    connection_status: str
    last_error: Optional[str] = None
    connected_at: Optional[str] = None
    last_verified_at: Optional[str] = None
    last_synced_at: Optional[str] = None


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
