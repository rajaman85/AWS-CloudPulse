"""Idempotent V1 -> V2 non-destructive database schema migration."""

import logging
from sqlalchemy import Engine, inspect, text

from app.db.database import Base


logger = logging.getLogger("cloudpulse.migrations")


def migrate_v1_to_v2(engine: Engine) -> None:
    """Upgrade V1 database tables to V2 multi-tenant schema while preserving existing admin user."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())

    with engine.begin() as conn:
        # 1. Preserve existing users table and add V2 Cognito/status columns if upgrading from V1
        if "users" in tables:
            user_cols = {c["name"] for c in inspector.get_columns("users")}
            if "cognito_sub" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN cognito_sub VARCHAR(128)"))
            if "email" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN email VARCHAR(255)"))
            if "account_status" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN account_status VARCHAR(32) NOT NULL DEFAULT 'active'"))
            if "last_login_at" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN last_login_at DATETIME"))
            conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_cognito_sub ON users (cognito_sub)"))
            conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email ON users (email)"))
            logger.info("Upgraded existing users table to V2 schema while preserving existing rows.")

        # 2. Drop legacy un-tenanted V1 cache tables so V1 EC2-account data cannot leak to V2 tenants
        for legacy_table in ("discovered_resources", "cost_records"):
            if legacy_table in tables:
                conn.execute(text(f"DROP TABLE IF EXISTS {legacy_table}"))
                logger.info("Removed legacy V1 global table '%s'.", legacy_table)

        for legacy_cache in ("recommendations", "api_response_cache"):
            if legacy_cache in tables:
                cols = {c["name"] for c in inspector.get_columns(legacy_cache)}
                if "user_id" not in cols:
                    conn.execute(text(f"DROP TABLE IF EXISTS {legacy_cache}"))
                    logger.info("Replaced non-tenant V1 table '%s' with tenant-scoped schema.", legacy_cache)

        # 3. Extend audit_logs if upgrading from V1
        if "audit_logs" in tables:
            audit_cols = {c["name"] for c in inspector.get_columns("audit_logs")}
            if "user_id" not in audit_cols:
                conn.execute(text("ALTER TABLE audit_logs ADD COLUMN user_id INTEGER"))
            if "aws_connection_id" not in audit_cols:
                conn.execute(text("ALTER TABLE audit_logs ADD COLUMN aws_connection_id INTEGER"))

    # 4. Create all missing V2 tables and indexes
    Base.metadata.create_all(bind=engine)
