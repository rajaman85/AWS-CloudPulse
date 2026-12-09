"""SQLAlchemy ORM models for CloudPulse."""

from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    """Dashboard user account for CloudPulse authentication."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="admin", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AppSetting(Base):
    """Key-value configuration stored persistently (region, budget target, etc.)."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class DiscoveredResource(Base):
    """Cached snapshot of discovered AWS resources."""

    __tablename__ = "discovered_resources"
    __table_args__ = (UniqueConstraint("resource_type", "resource_id", "region", name="uq_resource_identity"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    resource_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)  # ec2, s3, ebs, rds, lambda
    resource_id: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    region: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    state: Mapped[str] = mapped_column(String(64), default="unknown", nullable=False)
    metadata_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ApiResponseCache(Base):
    """TTL cache for expensive AWS API responses (especially Cost Explorer $0.01/request)."""

    __tablename__ = "api_response_cache"

    cache_key: Mapped[str] = mapped_column(String(255), primary_key=True)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class CostRecord(Base):
    """Historical Cost Explorer records persisted for trend auditing."""

    __tablename__ = "cost_records"
    __table_args__ = (UniqueConstraint("period_start", "period_end", "granularity", "service_name", "region", name="uq_cost_slice"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    period_start: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    period_end: Mapped[str] = mapped_column(String(32), nullable=False)
    granularity: Mapped[str] = mapped_column(String(16), nullable=False)  # DAILY | MONTHLY
    service_name: Mapped[str] = mapped_column(String(128), default="TOTAL", nullable=False)
    region: Mapped[str] = mapped_column(String(64), default="ALL", nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="USD", nullable=False)
    cost_type: Mapped[str] = mapped_column(String(32), default="actual_billed", nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class RecommendationRecord(Base):
    """Persisted optimization recommendations generated from real metrics."""

    __tablename__ = "recommendations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rec_key: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    resource_id: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    resource_type: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_metrics_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    observation_period: Mapped[str] = mapped_column(String(64), nullable=False)
    current_configuration: Mapped[str] = mapped_column(String(255), nullable=False)
    suggested_action: Mapped[str] = mapped_column(Text, nullable=False)
    estimated_monthly_savings_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    savings_note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    confidence_level: Mapped[str] = mapped_column(String(16), nullable=False)  # high | medium | low
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False)        # low | medium | high
    console_action_hint: Mapped[str] = mapped_column(Text, default="", nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditLog(Base):
    """Audit trail of manual refreshes, configuration changes, and logins."""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    detail: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
