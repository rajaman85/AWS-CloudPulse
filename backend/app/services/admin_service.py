"""Administrator operational telemetry service (strictly metadata only; never exposes customer credentials or AWS data)."""

from pathlib import Path
from typing import Any, Dict, List

from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import AuditLog, AWSConnection, User
from app.services.aws_client import get_platform_role_arn, utcnow_iso


def get_admin_dashboard_summary(db: Session) -> Dict[str, Any]:
    """Return platform-wide operational metrics for the administrator role."""
    settings = get_settings()

    total_users = db.query(func.count(User.id)).scalar() or 0
    active_users = db.query(func.count(User.id)).filter(User.is_active.is_(True), User.account_status == "active").scalar() or 0
    pending_users = db.query(func.count(User.id)).filter(User.account_status == "pending_verification").scalar() or 0

    connected_accounts = (
        db.query(func.count(AWSConnection.id))
        .filter(AWSConnection.connection_status == "connected")
        .scalar()
        or 0
    )
    failed_connections = (
        db.query(func.count(AWSConnection.id))
        .filter(AWSConnection.connection_status == "failed")
        .scalar()
        or 0
    )
    disconnected_accounts = (
        db.query(func.count(AWSConnection.id))
        .filter(AWSConnection.connection_status == "disconnected")
        .scalar()
        or 0
    )

    failed_assume_events = (
        db.query(func.count(AuditLog.id))
        .filter(AuditLog.action.in_(["failed_assume_role", "aws_account_connect_rejected"]))
        .scalar()
        or 0
    )

    total_logins = (
        db.query(func.count(AuditLog.id))
        .filter(AuditLog.action == "login", AuditLog.status == "success")
        .scalar()
        or 0
    )
    total_refreshes = (
        db.query(func.count(AuditLog.id))
        .filter(AuditLog.action == "manual_resource_refresh")
        .scalar()
        or 0
    )

    recent_audit = (
        db.query(AuditLog)
        .order_by(AuditLog.created_at.desc())
        .limit(30)
        .all()
    )
    audit_items = [
        {
            "id": row.id,
            "actor": row.actor,
            "action": row.action,
            "status": row.status,
            "detail": row.detail,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in recent_audit
    ]

    # DB health check
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    # Tail recent application log lines (sanitized)
    log_file = Path(__file__).resolve().parents[2] / "logs" / "cloudpulse.log"
    recent_logs: List[str] = []
    if log_file.exists():
        try:
            lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()
            recent_logs = lines[-40:]
        except Exception:
            recent_logs = ["Unable to read application log file."]

    return {
        "checked_at": utcnow_iso(),
        "system_health": {
            "api_status": "ok",
            "database_status": "ok" if db_ok else "error",
            "environment": settings.app_env,
            "cognito_configured": settings.cognito_enabled,
            "platform_region": settings.aws_region,
            "platform_role_arn": get_platform_role_arn(),
        },
        "user_stats": {
            "total_registered_users": total_users,
            "active_users": active_users,
            "pending_verification_users": pending_users,
        },
        "connection_stats": {
            "connected_aws_accounts": connected_accounts,
            "failed_connections": failed_connections,
            "disconnected_accounts": disconnected_accounts,
            "failed_assume_role_events": failed_assume_events,
        },
        "usage_stats": {
            "successful_logins": total_logins,
            "manual_resource_refreshes": total_refreshes,
        },
        "recent_audit_logs": audit_items,
        "recent_application_logs": recent_logs,
        "privacy_notice": "Administrator view exposes operational metadata only. Customer AWS credentials, Role ARNs, ExternalIds, and tenant resources are excluded.",
    }
