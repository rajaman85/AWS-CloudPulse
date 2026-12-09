"""Customer cross-account AWS connection onboarding, verification, and disconnection service."""

from pathlib import Path
import re
import secrets
from typing import Dict, Optional
from urllib.parse import urlencode

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import (
    ApiResponseCache,
    AuditLog,
    AWSConnection,
    BudgetAlertRecord,
    CostCache,
    RecommendationRecord,
    ResourceCache,
    User,
)
from app.services.aws_client import (
    assume_customer_role,
    classify_aws_error,
    clear_tenant_cache,
    get_platform_role_arn,
    invalidate_customer_session,
    utcnow,
)


ACCOUNT_ID_RE = re.compile(r"^\d{12}$")
ROLE_ARN_RE = re.compile(r"^arn:aws:iam::(\d{12}):role/([\w+=,.@/-]+)$")
CFN_TEMPLATE_PATH = Path(__file__).resolve().parents[3] / "deployment" / "cloudformation" / "cloudpulse-customer-role.yaml"


def mask_account_id(account_id: str) -> str:
    return f"****{account_id[-4:]}" if len(account_id) >= 4 else "****"


def get_cloudformation_template_yaml() -> str:
    if CFN_TEMPLATE_PATH.exists():
        return CFN_TEMPLATE_PATH.read_text(encoding="utf-8")
    return "# CloudFormation template file not found at deployment/cloudformation/cloudpulse-customer-role.yaml"


def start_onboarding(
    db: Session,
    user: User,
    claimed_account_id: str,
    region: str = "ap-south-1",
) -> Dict[str, object]:
    """Generate a unique cryptographically secure ExternalId and CloudFormation setup payload."""
    acct = claimed_account_id.strip()
    if not ACCOUNT_ID_RE.match(acct):
        raise ValueError("AWS Account ID must be a 12-digit number.")

    external_id = f"cp-{secrets.token_urlsafe(24)}"
    platform_role_arn = get_platform_role_arn()

    # Reuse or replace any pending (not yet connected) draft for this user, always issuing a fresh ExternalId
    pending = (
        db.query(AWSConnection)
        .filter(
            AWSConnection.user_id == user.id,
            AWSConnection.connection_status == "pending",
        )
        .first()
    )
    if pending:
        pending.aws_account_id = acct
        pending.region = region
        pending.external_id = external_id
        pending.role_arn = ""
        pending.last_error = None
        conn = pending
    else:
        conn = AWSConnection(
            user_id=user.id,
            aws_account_id=acct,
            role_arn="",
            external_id=external_id,
            region=region,
            monthly_budget_usd=get_settings().monthly_budget_usd,
            connection_status="pending",
        )
        db.add(conn)

    db.commit()
    db.refresh(conn)

    quick_create_params = urlencode(
        {
            "stackName": "CloudPulse-ReadOnly-Access",
            "param_CloudPulsePlatformRoleArn": platform_role_arn,
            "param_ExternalId": external_id,
            "param_RoleName": "CloudPulseCustomerRole",
        }
    )
    quick_create_base = f"https://{region}.console.aws.amazon.com/cloudformation/home?region={region}#/stacks/create/review?{quick_create_params}"

    return {
        "connection_id": conn.id,
        "aws_account_id_masked": mask_account_id(acct),
        "region": region,
        "external_id": external_id,
        "platform_role_arn": platform_role_arn,
        "recommended_role_name": "CloudPulseCustomerRole",
        "cloudformation_quick_create_url": quick_create_base,
        "cloudformation_template_yaml": get_cloudformation_template_yaml(),
    }


def verify_and_connect(
    db: Session,
    user: User,
    connection_id: int,
    role_arn: str,
    claimed_account_id: str,
    region: Optional[str] = None,
) -> AWSConnection:
    """Assume the customer's role via STS + ExternalId and confirm GetCallerIdentity matches claimed Account ID."""
    acct = claimed_account_id.strip()
    arn = role_arn.strip()

    if not ACCOUNT_ID_RE.match(acct):
        raise ValueError("Claimed AWS Account ID must be a 12-digit number.")

    match = ROLE_ARN_RE.match(arn)
    if not match:
        raise ValueError("Role ARN must match arn:aws:iam::<12-digit-account-id>:role/<RoleName>.")

    arn_account_id = match.group(1)
    if arn_account_id != acct:
        db.add(
            AuditLog(
                user_id=user.id,
                aws_connection_id=connection_id,
                actor=user.email or user.username,
                action="aws_account_connect_rejected",
                status="failed",
                detail="Role ARN account ID did not match claimed AWS Account ID.",
            )
        )
        db.commit()
        raise ValueError("The AWS Account ID in the Role ARN does not match the Account ID you entered.")

    conn = (
        db.query(AWSConnection)
        .filter(AWSConnection.id == connection_id, AWSConnection.user_id == user.id)
        .first()
    )
    if conn is None:
        raise PermissionError("AWS connection record not found for your account.")

    if conn.aws_account_id != acct:
        conn.aws_account_id = acct

    target_region = region or conn.region or get_settings().aws_region

    try:
        session, _ = assume_customer_role(
            role_arn=arn,
            external_id=conn.external_id,
            session_name=f"cloudpulse-verify-u{user.id}-c{conn.id}",
            region=target_region,
        )
        sts_customer = session.client("sts", region_name=target_region)
        ident = sts_customer.get_caller_identity()
        verified_account = ident.get("Account", "")

        if verified_account != acct:
            conn.connection_status = "failed"
            conn.last_error = "Verified STS account ID did not match claimed account ID."
            db.add(
                AuditLog(
                    user_id=user.id,
                    aws_connection_id=conn.id,
                    actor=user.email or user.username,
                    action="aws_account_connect_rejected",
                    status="failed",
                    detail="STS GetCallerIdentity returned a mismatched AWS account ID.",
                )
            )
            db.commit()
            raise ValueError("STS verification failed: returned AWS Account ID does not match your claimed Account ID.")

        # Disconnect any previously active connections for this user so active state stays unambiguous
        (
            db.query(AWSConnection)
            .filter(
                AWSConnection.user_id == user.id,
                AWSConnection.id != conn.id,
                AWSConnection.connection_status == "connected",
            )
            .update({"connection_status": "disconnected"}, synchronize_session=False)
        )

        now = utcnow()
        conn.role_arn = arn
        conn.region = target_region
        conn.connection_status = "connected"
        conn.last_error = None
        conn.connected_at = now
        conn.last_verified_at = now

        db.add(
            AuditLog(
                user_id=user.id,
                aws_connection_id=conn.id,
                actor=user.email or user.username,
                action="aws_account_connected",
                status="success",
                detail=f"Connected AWS account {mask_account_id(verified_account)} in {target_region}",
            )
        )
        db.commit()
        db.refresh(conn)
        return conn

    except ValueError:
        raise
    except Exception as exc:
        _, code, msg = classify_aws_error(exc)
        conn.connection_status = "failed"
        conn.last_error = f"{code}: {msg}"
        db.add(
            AuditLog(
                user_id=user.id,
                aws_connection_id=conn.id,
                actor=user.email or user.username,
                action="failed_assume_role",
                status="failed",
                detail=f"Verification failed ({code}) for connection {conn.id}",
            )
        )
        db.commit()
        raise RuntimeError(f"Cross-account STS AssumeRole failed ({code}): {msg}") from exc


def verify_existing_connection(db: Session, user: User, connection_id: int) -> AWSConnection:
    """Re-verify an existing connection belonging to the authenticated user."""
    conn = (
        db.query(AWSConnection)
        .filter(AWSConnection.id == connection_id, AWSConnection.user_id == user.id)
        .first()
    )
    if conn is None:
        raise PermissionError("AWS connection not found for your account.")
    if not conn.role_arn:
        raise ValueError("Connection has no Role ARN configured yet.")

    invalidate_customer_session(user.id, conn.id)
    try:
        session, _ = assume_customer_role(
            role_arn=conn.role_arn,
            external_id=conn.external_id,
            session_name=f"cloudpulse-reverify-u{user.id}-c{conn.id}",
            region=conn.region,
        )
        ident = session.client("sts", region_name=conn.region).get_caller_identity()
        if ident.get("Account") != conn.aws_account_id:
            raise ValueError("STS account ID mismatch during verification.")
        conn.connection_status = "connected"
        conn.last_verified_at = utcnow()
        conn.last_error = None
        db.add(
            AuditLog(
                user_id=user.id,
                aws_connection_id=conn.id,
                actor=user.email or user.username,
                action="aws_connection_verified",
                status="success",
                detail=f"Verified connection {conn.id} ({mask_account_id(conn.aws_account_id)})",
            )
        )
        db.commit()
        db.refresh(conn)
        return conn
    except Exception as exc:
        _, code, msg = classify_aws_error(exc)
        conn.connection_status = "failed"
        conn.last_error = f"{code}: {msg}"
        db.add(
            AuditLog(
                user_id=user.id,
                aws_connection_id=conn.id,
                actor=user.email or user.username,
                action="failed_assume_role",
                status="failed",
                detail=f"Re-verification failed ({code}) for connection {conn.id}",
            )
        )
        db.commit()
        raise RuntimeError(f"Verification failed ({code}): {msg}") from exc


def disconnect_connection(db: Session, user: User, connection_id: int) -> Dict[str, object]:
    """Disconnect AWS account, purge cached credentials & tenant data, and keep audit history."""
    conn = (
        db.query(AWSConnection)
        .filter(AWSConnection.id == connection_id, AWSConnection.user_id == user.id)
        .first()
    )
    if conn is None:
        raise PermissionError("AWS connection not found for your account.")

    invalidate_customer_session(user.id, conn.id)
    clear_tenant_cache(db, user.id, conn.id)

    db.query(ResourceCache).filter(
        ResourceCache.user_id == user.id, ResourceCache.aws_connection_id == conn.id
    ).delete(synchronize_session=False)
    db.query(CostCache).filter(
        CostCache.user_id == user.id, CostCache.aws_connection_id == conn.id
    ).delete(synchronize_session=False)
    db.query(RecommendationRecord).filter(
        RecommendationRecord.user_id == user.id, RecommendationRecord.aws_connection_id == conn.id
    ).delete(synchronize_session=False)
    db.query(BudgetAlertRecord).filter(
        BudgetAlertRecord.user_id == user.id, BudgetAlertRecord.aws_connection_id == conn.id
    ).delete(synchronize_session=False)
    db.query(ApiResponseCache).filter(
        ApiResponseCache.user_id == user.id, ApiResponseCache.aws_connection_id == conn.id
    ).delete(synchronize_session=False)

    conn.connection_status = "disconnected"
    conn.last_error = None

    db.add(
        AuditLog(
            user_id=user.id,
            aws_connection_id=conn.id,
            actor=user.email or user.username,
            action="aws_account_disconnected",
            status="success",
            detail=f"Disconnected AWS account {mask_account_id(conn.aws_account_id)} and purged cached account data.",
        )
    )
    db.commit()

    return {
        "disconnected": True,
        "connection_id": conn.id,
        "aws_account_id_masked": mask_account_id(conn.aws_account_id),
        "revocation_instructions": [
            "Open your AWS Management Console -> IAM -> Roles.",
            "Locate 'CloudPulseCustomerRole' (or the CloudFormation stack 'CloudPulse-ReadOnly-Access').",
            "Delete the CloudFormation stack or delete the IAM role to completely revoke cross-account trust.",
        ],
    }
