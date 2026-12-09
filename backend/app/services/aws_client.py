"""Centralized multi-tenant AWS STS Connection Manager and tenant-scoped caching."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import logging
import os
import threading
from typing import Any, Dict, Optional, Tuple

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError, PartialCredentialsError, ProfileNotFound
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import ApiResponseCache, AuditLog, AWSConnection, User


logger = logging.getLogger("cloudpulse.aws")

BOTO_CONFIG = Config(
    connect_timeout=5,
    read_timeout=15,
    retries={"max_attempts": 2, "mode": "standard"},
)


class AwsConnectionRequiredError(Exception):
    """Raised when a customer has no active connected AWS account."""

    def __init__(self, message: str = "No active AWS account is connected to your profile.", code: str = "AwsConnectionRequired"):
        super().__init__(message)
        self.message = message
        self.code = code


class ConnectionAccessDeniedError(Exception):
    """Raised when a user attempts to access an AWS connection they do not own."""


@dataclass
class _CachedStsCredentials:
    access_key_id: str
    secret_access_key: str
    session_token: str
    expiration: datetime
    role_arn: str


@dataclass
class CustomerAwsContext:
    """Isolated per-request AWS session & metadata for a verified customer connection."""

    user: User
    connection: AWSConnection
    region: str
    session: boto3.Session

    def client(self, service_name: str, region_override: Optional[str] = None):
        return self.session.client(service_name, region_name=region_override or self.region, config=BOTO_CONFIG)


# In-memory temporary STS credentials keyed STRICTLY by (user_id, connection_id).
# Never shared across users, never persisted to disk, never logged.
_sts_lock = threading.Lock()
_sts_cache: Dict[Tuple[int, int], _CachedStsCredentials] = {}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def utcnow_iso() -> str:
    return utcnow().isoformat()


def create_platform_session(region: Optional[str] = None) -> boto3.Session:
    """Create a Boto3 session using the CloudPulse EC2 IAM role ONLY for STS AssumeRole & public Pricing."""
    settings = get_settings()
    target_region = region or settings.aws_region
    profile = settings.aws_profile.strip() if settings.aws_profile else ""
    if profile:
        return boto3.Session(profile_name=profile, region_name=target_region)
    if "AWS_PROFILE" in os.environ and not os.environ["AWS_PROFILE"].strip():
        os.environ.pop("AWS_PROFILE", None)
    return boto3.Session(region_name=target_region)


def get_platform_client(service_name: str, region: Optional[str] = None):
    """Platform-level Boto3 client (restricted to STS and public Pricing only)."""
    if service_name not in {"sts", "pricing"}:
        raise PermissionError(f"Platform role must not directly query customer service '{service_name}'.")
    return create_platform_session(region=region).client(service_name, config=BOTO_CONFIG)


def get_platform_role_arn() -> str:
    """Return configured platform EC2 role ARN, or derive dynamically via STS if unset."""
    settings = get_settings()
    if settings.cloudpulse_platform_role_arn.strip():
        return settings.cloudpulse_platform_role_arn.strip()
    try:
        sts = get_platform_client("sts")
        ident = sts.get_caller_identity()
        arn = ident.get("Arn", "")
        # Convert sts::ACCOUNT:assumed-role/RoleName/InstanceId -> iam::ACCOUNT:role/RoleName
        if ":assumed-role/" in arn:
            acct = ident["Account"]
            role_name = arn.split(":assumed-role/")[1].split("/")[0]
            return f"arn:aws:iam::{acct}:role/{role_name}"
        return arn
    except Exception:
        return "arn:aws:iam::<PLATFORM_ACCOUNT_ID>:role/CloudPulse-EC2-Role"


def invalidate_customer_session(user_id: int, connection_id: Optional[int] = None) -> None:
    """Purge cached temporary STS credentials for a user or specific connection."""
    with _sts_lock:
        if connection_id is not None:
            _sts_cache.pop((user_id, connection_id), None)
        else:
            keys = [k for k in _sts_cache if k[0] == user_id]
            for k in keys:
                _sts_cache.pop(k, None)


def clear_all_sts_cache() -> None:
    """Testing helper to clear in-memory STS credential cache."""
    with _sts_lock:
        _sts_cache.clear()


def assume_customer_role(
    role_arn: str,
    external_id: str,
    session_name: str,
    region: str = "ap-south-1",
) -> Tuple[boto3.Session, datetime]:
    """Perform STS AssumeRole with mandatory ExternalId and return a fresh isolated Boto3 session."""
    if not external_id or len(external_id) < 8:
        raise ValueError("A valid ExternalId is mandatory for cross-account AssumeRole.")

    settings = get_settings()
    sts = get_platform_client("sts", region=region)
    resp = sts.assume_role(
        RoleArn=role_arn,
        RoleSessionName=session_name[:64],
        ExternalId=external_id,
        DurationSeconds=settings.sts_session_duration_seconds,
    )
    creds = resp["Credentials"]
    expiration = creds["Expiration"]
    if expiration.tzinfo is None:
        expiration = expiration.replace(tzinfo=timezone.utc)

    session = boto3.Session(
        aws_access_key_id=creds["AccessKeyId"],
        aws_secret_access_key=creds["SecretAccessKey"],
        aws_session_token=creds["SessionToken"],
        region_name=region,
    )
    return session, expiration


def get_active_customer_connection(
    db: Session,
    user: User,
    connection_id: Optional[int] = None,
) -> AWSConnection:
    """Resolve and strictly verify ownership of an active customer AWS connection."""
    if connection_id is not None:
        conn = db.query(AWSConnection).filter(AWSConnection.id == connection_id).first()
        if conn is None or conn.user_id != user.id:
            raise ConnectionAccessDeniedError("Requested AWS connection does not belong to the authenticated user.")
        if conn.connection_status != "connected":
            raise AwsConnectionRequiredError(
                f"AWS connection is '{conn.connection_status}'. Reconnect your AWS account to view live data.",
                code="AwsConnectionDisconnected",
            )
        return conn

    conn = (
        db.query(AWSConnection)
        .filter(
            AWSConnection.user_id == user.id,
            AWSConnection.connection_status == "connected",
        )
        .order_by(AWSConnection.connected_at.desc(), AWSConnection.id.desc())
        .first()
    )
    if conn is None:
        raise AwsConnectionRequiredError(
            "No AWS account is connected to your CloudPulse profile. Go to Connect AWS Account or switch to Demo Mode."
        )
    return conn


def get_customer_context(
    db: Session,
    user: User,
    region_override: Optional[str] = None,
    connection_id: Optional[int] = None,
    force_fresh_sts: bool = False,
) -> CustomerAwsContext:
    """Obtain an isolated, verified Boto3 session assumed into the authenticated customer's IAM role."""
    conn = get_active_customer_connection(db, user, connection_id=connection_id)
    target_region = region_override or conn.region or get_settings().aws_region
    cache_key = (user.id, conn.id)

    now = utcnow()
    if not force_fresh_sts:
        with _sts_lock:
            cached = _sts_cache.get(cache_key)
            if (
                cached is not None
                and cached.role_arn == conn.role_arn
                and cached.expiration > (now + timedelta(minutes=5))
            ):
                session = boto3.Session(
                    aws_access_key_id=cached.access_key_id,
                    aws_secret_access_key=cached.secret_access_key,
                    aws_session_token=cached.session_token,
                    region_name=target_region,
                )
                return CustomerAwsContext(user=user, connection=conn, region=target_region, session=session)

    try:
        session, expiration = assume_customer_role(
            role_arn=conn.role_arn,
            external_id=conn.external_id,
            session_name=f"cloudpulse-u{user.id}-c{conn.id}",
            region=target_region,
        )
        frozen = session.get_credentials().get_frozen_credentials()
        with _sts_lock:
            _sts_cache[cache_key] = _CachedStsCredentials(
                access_key_id=frozen.access_key,
                secret_access_key=frozen.secret_key,
                session_token=frozen.token or "",
                expiration=expiration,
                role_arn=conn.role_arn,
            )
        conn.last_verified_at = now
        conn.last_error = None
        db.commit()
        return CustomerAwsContext(user=user, connection=conn, region=target_region, session=session)
    except Exception as exc:
        _, code, msg = classify_aws_error(exc)
        invalidate_customer_session(user.id, conn.id)
        conn.last_error = f"{code}: {msg}"
        db.add(
            AuditLog(
                user_id=user.id,
                aws_connection_id=conn.id,
                actor=user.email or user.username,
                action="failed_assume_role",
                status="failed",
                detail=f"AssumeRole failed ({code}) for connection {conn.id}",
            )
        )
        db.commit()
        raise AwsConnectionRequiredError(
            f"Unable to assume your AWS role ({code}): {msg}",
            code=code,
        ) from exc


def classify_aws_error(exc: Exception) -> Tuple[str, str, str]:
    """Return (status, error_code, human_message) without leaking credentials or ExternalId."""
    if isinstance(exc, AwsConnectionRequiredError):
        return ("unavailable", exc.code, exc.message)
    if isinstance(exc, (NoCredentialsError, PartialCredentialsError)):
        return (
            "unavailable",
            "NoCredentialsError",
            "Platform AWS credentials are unavailable to perform STS AssumeRole.",
        )
    if isinstance(exc, ProfileNotFound):
        return ("unavailable", "ProfileNotFound", f"Configured AWS CLI profile was not found: {exc}")
    if isinstance(exc, ClientError):
        err = exc.response.get("Error", {})
        code = err.get("Code", "ClientError")
        msg = err.get("Message", str(exc))
        if code in {"AccessDenied", "AccessDeniedException", "UnauthorizedOperation", "AuthFailure"}:
            return ("unavailable", code, f"AWS permission denied ({code}): {msg}")
        if code in {"ExpiredToken", "ExpiredTokenException", "InvalidClientTokenId"}:
            return ("unavailable", code, f"Temporary AWS credentials expired or invalid ({code}): {msg}")
        if code in {"DataUnavailableException", "LimitExceededException"}:
            return ("unavailable", code, f"AWS data is temporarily unavailable ({code}): {msg}")
        return ("error", code, f"AWS API error ({code}): {msg}")
    if isinstance(exc, BotoCoreError):
        return ("unavailable", exc.__class__.__name__, f"AWS connection error: {exc}")
    return ("error", exc.__class__.__name__, f"Unexpected error: {exc}")


def tenant_cache_key(user_id: int, connection_id: int, suffix: str) -> str:
    """Build a strictly tenant-scoped cache key."""
    return f"u:{user_id}:c:{connection_id}:{suffix}"


def get_cached_payload(db: Session, user_id: int, connection_id: int, suffix: str) -> Optional[Dict[str, Any]]:
    """Fetch a non-expired JSON payload strictly owned by (user_id, connection_id)."""
    key = tenant_cache_key(user_id, connection_id, suffix)
    row = (
        db.query(ApiResponseCache)
        .filter(
            ApiResponseCache.cache_key == key,
            ApiResponseCache.user_id == user_id,
            ApiResponseCache.aws_connection_id == connection_id,
        )
        .first()
    )
    if not row:
        return None
    expires_at = row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= utcnow():
        return None
    try:
        return json.loads(row.payload_json)
    except json.JSONDecodeError:
        return None


def set_cached_payload(
    db: Session,
    user_id: int,
    connection_id: int,
    suffix: str,
    payload: Dict[str, Any],
    ttl_seconds: int,
) -> None:
    """Persist a tenant-owned JSON payload in the cache table."""
    now = utcnow()
    expires_at = now + timedelta(seconds=ttl_seconds)
    key = tenant_cache_key(user_id, connection_id, suffix)
    serialized = json.dumps(payload, default=str)
    row = db.query(ApiResponseCache).filter(ApiResponseCache.cache_key == key).first()
    if row:
        row.user_id = user_id
        row.aws_connection_id = connection_id
        row.payload_json = serialized
        row.expires_at = expires_at
        row.updated_at = now
    else:
        db.add(
            ApiResponseCache(
                cache_key=key,
                user_id=user_id,
                aws_connection_id=connection_id,
                payload_json=serialized,
                expires_at=expires_at,
                updated_at=now,
            )
        )
    db.commit()


def clear_tenant_cache(db: Session, user_id: int, connection_id: Optional[int] = None, suffix_prefix: str = "") -> int:
    """Invalidate cached entries belonging exclusively to the given user (and optional connection)."""
    q = db.query(ApiResponseCache).filter(ApiResponseCache.user_id == user_id)
    if connection_id is not None:
        q = q.filter(ApiResponseCache.aws_connection_id == connection_id)
    if suffix_prefix:
        prefix = f"u:{user_id}:c:{connection_id}:{suffix_prefix}" if connection_id else f"u:{user_id}:"
        q = q.filter(ApiResponseCache.cache_key.like(f"{prefix}%"))
    deleted = q.delete(synchronize_session=False)
    db.commit()
    return deleted
