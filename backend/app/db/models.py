"""Multi-tenant SQLAlchemy ORM models for CloudPulse V2."""

from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    """CloudPulse user account (Cognito standard users + preserved local admin)."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    cognito_sub: Mapped[str | None] = mapped_column(String(128), unique=True, index=True, nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), unique=True, index=True, nullable=True)
    password_hash: Mapped[str | None] = mapped_column(String(256), nullable=True)
    role: Mapped[str] = mapped_column(String(32), default="user", index=True, nullable=False)  # admin | user
    account_status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    aws_connections: Mapped[list["AWSConnection"]] = relationship(
        "AWSConnection", back_populates="user", cascade="all, delete-orphan"
    )


class AWSConnection(Base):
    """Customer cross-account IAM role connection owned by a single user."""

    __tablename__ = "aws_connections"
    __table_args__ = (
        Index("ix_aws_conn_user_status", "user_id", "connection_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    aws_account_id: Mapped[str] = mapped_column(String(12), index=True, nullable=False)
    role_arn: Mapped[str] = mapped_column(String(255), nullable=False)
    external_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    region: Mapped[str] = mapped_column(String(32), default="ap-south-1", nullable=False)
    monthly_budget_usd: Mapped[float] = mapped_column(Float, default=5.0, nullable=False)
    connection_status: Mapped[str] = mapped_column(
        String(32), default="pending", index=True, nullable=False
    )  # pending | connected | disconnected | failed
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    connected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    user: Mapped["User"] = relationship("User", back_populates="aws_connections")


class AppSetting(Base):
    """Platform-level key-value configuration."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ResourceCache(Base):
    """Tenant-isolated cache of discovered AWS resources."""

    __tablename__ = "resource_cache"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "aws_connection_id", "resource_type", "resource_id", "region",
            name="uq_tenant_resource_identity",
        ),
        Index("ix_resource_cache_tenant", "user_id", "aws_connection_id", "resource_type"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    aws_connection_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("aws_connections.id", ondelete="CASCADE"), index=True, nullable=False
    )
    resource_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    resource_id: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    region: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    state: Mapped[str] = mapped_column(String(64), default="unknown", nullable=False)
    resource_data: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    last_updated: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ApiResponseCache(Base):
    """Tenant-scoped TTL cache for AWS API payloads (especially Cost Explorer)."""

    __tablename__ = "api_response_cache"
    __table_args__ = (
        Index("ix_api_cache_tenant", "user_id", "aws_connection_id"),
    )

    cache_key: Mapped[str] = mapped_column(String(320), primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=True
    )
    aws_connection_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("aws_connections.id", ondelete="CASCADE"), index=True, nullable=True
    )
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class CostCache(Base):
    """Tenant-isolated Cost Explorer billing records."""

    __tablename__ = "cost_cache"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "aws_connection_id", "period", "service", "region",
            name="uq_tenant_cost_slice",
        ),
        Index("ix_cost_cache_tenant", "user_id", "aws_connection_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    aws_connection_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("aws_connections.id", ondelete="CASCADE"), index=True, nullable=False
    )
    period: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    service: Mapped[str] = mapped_column(String(128), default="TOTAL", nullable=False)
    region: Mapped[str] = mapped_column(String(64), default="ALL", nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="USD", nullable=False)
    cost_type: Mapped[str] = mapped_column(String(32), default="actual_billed", nullable=False)
    last_updated: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class RecommendationRecord(Base):
    """Tenant-isolated optimization recommendations."""

    __tablename__ = "recommendations"
    __table_args__ = (
        UniqueConstraint("user_id", "aws_connection_id", "rec_key", name="uq_tenant_recommendation"),
        Index("ix_recs_tenant", "user_id", "aws_connection_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    aws_connection_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("aws_connections.id", ondelete="CASCADE"), index=True, nullable=False
    )
    rec_key: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    resource_id: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    recommendation_type: Mapped[str] = mapped_column(String(64), nullable=False)
    details: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    estimated_savings: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class BudgetAlertRecord(Base):
    """Tenant-isolated Budgets and Alerts snapshot."""

    __tablename__ = "budgets_alerts"
    __table_args__ = (
        UniqueConstraint("user_id", "aws_connection_id", "budget_name", name="uq_tenant_budget"),
        Index("ix_budgets_tenant", "user_id", "aws_connection_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    aws_connection_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("aws_connections.id", ondelete="CASCADE"), index=True, nullable=False
    )
    budget_name: Mapped[str] = mapped_column(String(255), nullable=False)
    budget_details: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    alert_details: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    last_updated: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditLog(Base):
    """Operational & security audit trail (never stores passwords, tokens, or AWS credentials)."""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    aws_connection_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("aws_connections.id", ondelete="SET NULL"), index=True, nullable=True
    )
    actor: Mapped[str] = mapped_column(String(255), nullable=False)
    action: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    detail: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)
