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


# ---------------------------------------------------------------------------
# CloudPulse V3 Advanced FinOps Models
# ---------------------------------------------------------------------------


class ArchitectureProject(Base):
    """Saved Architecture Cost Twin design scoped to a single authenticated user."""

    __tablename__ = "architecture_projects"
    __table_args__ = (
        Index("ix_arch_proj_user_updated", "user_id", "updated_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    aws_connection_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("aws_connections.id", ondelete="SET NULL"), index=True, nullable=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    region: Mapped[str] = mapped_column(String(32), default="ap-south-1", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="draft", nullable=False)
    last_estimated_monthly_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    components: Mapped[list["ArchitectureComponent"]] = relationship(
        "ArchitectureComponent", back_populates="project", cascade="all, delete-orphan"
    )
    connections: Mapped[list["ArchitectureConnection"]] = relationship(
        "ArchitectureConnection", back_populates="project", cascade="all, delete-orphan"
    )


class ArchitectureComponent(Base):
    """Individual AWS service node within an Architecture Cost Twin project."""

    __tablename__ = "architecture_components"
    __table_args__ = (
        UniqueConstraint("project_id", "node_key", name="uq_arch_component_node"),
        Index("ix_arch_comp_proj_user", "project_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("architecture_projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    node_key: Mapped[str] = mapped_column(String(64), nullable=False)
    service_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    label: Mapped[str] = mapped_column(String(128), nullable=False)
    region: Mapped[str] = mapped_column(String(32), default="ap-south-1", nullable=False)
    pos_x: Mapped[float] = mapped_column(Float, default=80.0, nullable=False)
    pos_y: Mapped[float] = mapped_column(Float, default=80.0, nullable=False)
    config_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    project: Mapped["ArchitectureProject"] = relationship("ArchitectureProject", back_populates="components")


class ArchitectureConnection(Base):
    """Directed visual/logical link between two ArchitectureComponent nodes."""

    __tablename__ = "architecture_connections"
    __table_args__ = (
        UniqueConstraint("project_id", "source_node_key", "target_node_key", name="uq_arch_edge"),
        Index("ix_arch_edge_proj_user", "project_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("architecture_projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source_node_key: Mapped[str] = mapped_column(String(64), nullable=False)
    target_node_key: Mapped[str] = mapped_column(String(64), nullable=False)
    relationship_label: Mapped[str] = mapped_column(String(64), default="routes_to", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    project: Mapped["ArchitectureProject"] = relationship("ArchitectureProject", back_populates="connections")


class ArchitectureCostEstimate(Base):
    """Persisted cost estimate snapshot for an Architecture Cost Twin project."""

    __tablename__ = "architecture_cost_estimates"
    __table_args__ = (
        Index("ix_arch_est_proj", "project_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("architecture_projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    total_monthly_usd: Mapped[float] = mapped_column(Float, nullable=False)
    total_annual_usd: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="USD", nullable=False)
    pricing_source: Mapped[str] = mapped_column(String(64), nullable=False)
    breakdown_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ArchitectureEstimateAssumption(Base):
    """Explicit assumption attached to a persisted ArchitectureCostEstimate."""

    __tablename__ = "architecture_estimate_assumptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    estimate_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("architecture_cost_estimates.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    component_node_key: Mapped[str] = mapped_column(String(64), default="GLOBAL", nullable=False)
    service_type: Mapped[str] = mapped_column(String(32), default="architecture", nullable=False)
    assumption_text: Mapped[str] = mapped_column(Text, nullable=False)
    pricing_source: Mapped[str] = mapped_column(String(64), default="fallback_estimate", nullable=False)


class ArchitectureActualComparison(Base):
    """Saved Planned vs Actual Cost Explorer comparison snapshot."""

    __tablename__ = "architecture_actual_comparisons"
    __table_args__ = (
        Index("ix_arch_cmp_proj_user", "project_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("architecture_projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    aws_connection_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("aws_connections.id", ondelete="SET NULL"), index=True, nullable=True
    )
    billing_period_start: Mapped[str] = mapped_column(String(32), nullable=False)
    billing_period_end: Mapped[str] = mapped_column(String(32), nullable=False)
    planned_monthly_usd: Mapped[float] = mapped_column(Float, nullable=False)
    actual_spend_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    forecast_spend_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    difference_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    deviation_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    comparison_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    explanation: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class BillingInvestigation(Base):
    """Persisted Bill Detective AI billing investigation scoped to an authenticated user."""

    __tablename__ = "billing_investigations"
    __table_args__ = (
        Index("ix_bill_inv_user_created", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    aws_connection_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("aws_connections.id", ondelete="SET NULL"), index=True, nullable=True
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    main_finding: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    relevant_services_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    possible_causes_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    recommended_actions_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    confidence_level: Mapped[str] = mapped_column(String(32), default="medium", nullable=False)
    engine_mode: Mapped[str] = mapped_column(String(32), default="deterministic_rules", nullable=False)
    data_origin: Mapped[str] = mapped_column(String(32), default="unavailable", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)


class BudgetRecord(Base):
    """User-managed Smart Budget Guardian budget definition."""

    __tablename__ = "budgets"
    __table_args__ = (
        Index("ix_budget_user_active", "user_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    aws_connection_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("aws_connections.id", ondelete="SET NULL"), index=True, nullable=True
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    monthly_limit_usd: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="USD", nullable=False)
    period_type: Mapped[str] = mapped_column(String(32), default="MONTHLY", nullable=False)
    email_alerts_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    in_app_alerts_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    thresholds: Mapped[list["BudgetThreshold"]] = relationship(
        "BudgetThreshold", back_populates="budget", cascade="all, delete-orphan"
    )


class BudgetThreshold(Base):
    """Custom alert threshold attached to a Smart Budget Guardian budget."""

    __tablename__ = "budget_thresholds"
    __table_args__ = (
        UniqueConstraint("budget_id", "threshold_pct", "metric_type", name="uq_budget_threshold"),
        Index("ix_budget_thresh_user", "budget_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    budget_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("budgets.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    threshold_pct: Mapped[float] = mapped_column(Float, nullable=False)
    metric_type: Mapped[str] = mapped_column(String(32), default="ACTUAL", nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    budget: Mapped["BudgetRecord"] = relationship("BudgetRecord", back_populates="thresholds")


class NotificationRecord(Base):
    """Tenant-scoped in-app notifications generated by Smart Budget Guardian."""

    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notif_user_read_created", "user_id", "is_read", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    aws_connection_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("aws_connections.id", ondelete="SET NULL"), index=True, nullable=True
    )
    budget_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("budgets.id", ondelete="SET NULL"), index=True, nullable=True
    )
    category: Mapped[str] = mapped_column(String(64), default="budget_threshold", nullable=False)
    severity: Mapped[str] = mapped_column(String(32), default="warning", nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    dedupe_key: Mapped[str | None] = mapped_column(String(192), index=True, nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)
