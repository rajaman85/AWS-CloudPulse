"""AWS Boto3 session management, error classification, and SQLite/SQLAlchemy API cache."""

from datetime import datetime, timedelta, timezone
import json
import logging
import os
from typing import Any, Dict, Optional, Tuple

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError, PartialCredentialsError, ProfileNotFound
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import ApiResponseCache, AppSetting
from app.schemas.aws import AccountConnectionStatus


logger = logging.getLogger("cloudpulse.aws")

BOTO_CONFIG = Config(
    connect_timeout=5,
    read_timeout=15,
    retries={"max_attempts": 2, "mode": "standard"},
)


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_active_region(db: Session) -> str:
    """Return configured AWS region from persistent settings or env default."""
    row = db.query(AppSetting).filter(AppSetting.key == "aws_region").first()
    if row and row.value:
        return row.value
    return get_settings().aws_region


def get_active_budget_target(db: Session) -> float:
    """Return configured monthly budget reference in USD."""
    row = db.query(AppSetting).filter(AppSetting.key == "monthly_budget_usd").first()
    if row and row.value:
        try:
            return float(row.value)
        except ValueError:
            pass
    return get_settings().monthly_budget_usd


def create_boto_session(region: Optional[str] = None) -> boto3.Session:
    """Create a Boto3 session using EC2 instance role in production or profile/temp creds locally."""
    settings = get_settings()
    target_region = region or settings.aws_region
    profile = settings.aws_profile.strip() if settings.aws_profile else ""
    if profile:
        return boto3.Session(profile_name=profile, region_name=target_region)
    # Guard against systemd EnvironmentFile setting AWS_PROFILE="" which botocore treats as a literal profile name
    if "AWS_PROFILE" in os.environ and not os.environ["AWS_PROFILE"].strip():
        os.environ.pop("AWS_PROFILE", None)
    return boto3.Session(region_name=target_region)


def get_aws_client(service_name: str, region: Optional[str] = None):
    """Build a Boto3 client with safe timeouts and retries."""
    session = create_boto_session(region=region)
    return session.client(service_name, config=BOTO_CONFIG)


def classify_aws_error(exc: Exception) -> Tuple[str, str, str]:
    """Return (status, error_code, human_message) without exposing secrets."""
    if isinstance(exc, (NoCredentialsError, PartialCredentialsError)):
        return (
            "unavailable",
            "NoCredentialsError",
            "AWS credentials are not configured in this environment. Attach an EC2 IAM role in production or configure a local AWS profile/temporary credentials.",
        )
    if isinstance(exc, ProfileNotFound):
        return (
            "unavailable",
            "ProfileNotFound",
            f"Configured AWS CLI profile was not found: {exc}",
        )
    if isinstance(exc, ClientError):
        err = exc.response.get("Error", {})
        code = err.get("Code", "ClientError")
        msg = err.get("Message", str(exc))
        if code in {"AccessDenied", "AccessDeniedException", "UnauthorizedOperation", "AuthFailure"}:
            return (
                "unavailable",
                code,
                f"AWS permission denied ({code}): {msg}",
            )
        if code in {"ExpiredToken", "ExpiredTokenException", "InvalidClientTokenId"}:
            return (
                "unavailable",
                code,
                f"AWS credentials are invalid or expired ({code}): {msg}",
            )
        if code in {"DataUnavailableException", "LimitExceededException"}:
            return (
                "unavailable",
                code,
                f"AWS data is temporarily unavailable ({code}): {msg}",
            )
        return ("error", code, f"AWS API error ({code}): {msg}")
    if isinstance(exc, BotoCoreError):
        return ("unavailable", exc.__class__.__name__, f"AWS connection error: {exc}")
    return ("error", exc.__class__.__name__, f"Unexpected error: {exc}")


def check_account_connection(db: Session, region: Optional[str] = None) -> AccountConnectionStatus:
    """Verify live AWS connectivity via STS GetCallerIdentity without exposing full account ID or secrets."""
    active_region = region or get_active_region(db)
    settings = get_settings()
    cred_source = (
        f"AWS CLI Profile ({settings.aws_profile})"
        if settings.aws_profile.strip()
        else "Default Boto3 Chain (EC2 IAM Role / Env / Temp Credentials)"
    )

    try:
        sts = get_aws_client("sts", region=active_region)
        ident = sts.get_caller_identity()
        account_id = ident.get("Account", "")
        masked = f"****{account_id[-4:]}" if len(account_id) >= 4 else "****"
        arn = ident.get("Arn", "")
        if ":assumed-role/" in arn:
            caller_type = "IAM Assumed Role / EC2 Instance Profile"
        elif ":user/" in arn:
            caller_type = "IAM User"
        elif ":root" in arn:
            caller_type = "Root User (not recommended for app runtime)"
        else:
            caller_type = "AWS Principal"

        return AccountConnectionStatus(
            connected=True,
            credential_source=cred_source,
            region=active_region,
            account_id_masked=masked,
            caller_arn_type=caller_type,
            message="Connected to AWS STS successfully.",
            error_code=None,
            checked_at=utcnow_iso(),
        )
    except Exception as exc:
        _, code, message = classify_aws_error(exc)
        logger.warning("STS connection check failed (%s): %s", code, message)
        return AccountConnectionStatus(
            connected=False,
            credential_source=cred_source,
            region=active_region,
            account_id_masked=None,
            caller_arn_type=None,
            message=message,
            error_code=code,
            checked_at=utcnow_iso(),
        )


def get_cached_payload(db: Session, cache_key: str) -> Optional[Dict[str, Any]]:
    """Fetch a non-expired JSON payload from SQLite/SQLAlchemy cache."""
    row = db.query(ApiResponseCache).filter(ApiResponseCache.cache_key == cache_key).first()
    if not row:
        return None
    expires_at = row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= datetime.now(timezone.utc):
        return None
    try:
        return json.loads(row.payload_json)
    except json.JSONDecodeError:
        return None


def set_cached_payload(db: Session, cache_key: str, payload: Dict[str, Any], ttl_seconds: int) -> None:
    """Persist a JSON payload in the cache table."""
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=ttl_seconds)
    serialized = json.dumps(payload, default=str)
    row = db.query(ApiResponseCache).filter(ApiResponseCache.cache_key == cache_key).first()
    if row:
        row.payload_json = serialized
        row.expires_at = expires_at
        row.updated_at = now
    else:
        db.add(
            ApiResponseCache(
                cache_key=cache_key,
                payload_json=serialized,
                expires_at=expires_at,
                updated_at=now,
            )
        )
    db.commit()


def clear_cache_prefix(db: Session, prefix: str) -> int:
    """Invalidate cached entries matching a prefix."""
    deleted = (
        db.query(ApiResponseCache)
        .filter(ApiResponseCache.cache_key.like(f"{prefix}%"))
        .delete(synchronize_session=False)
    )
    db.commit()
    return deleted
