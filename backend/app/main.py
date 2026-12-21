"""FastAPI application entrypoint for CloudPulse V2."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import (
    account,
    admin,
    architectures,
    auth,
    bill_detective,
    budgets,
    connections,
    costs,
    health,
    metrics,
    recommendations,
    resources,
    simulator,
)
from app.core.config import get_settings
from app.core.logging_config import setup_logging
from app.core.security import hash_password
from app.db.database import SessionLocal, engine
from app.db.migrations import migrate_v1_to_v2
from app.db.models import User


settings = get_settings()
log_path = Path(__file__).resolve().parents[1] / "logs" / "cloudpulse.log"
logger = setup_logging(debug=settings.debug, log_file=log_path)


def init_db_and_seed() -> None:
    """Run non-destructive V1->V2 migration and preserve/seed the local admin account."""
    migrate_v1_to_v2(engine)
    db = SessionLocal()
    try:
        existing_admin = db.query(User).filter(User.username == settings.admin_username).first()
        if existing_admin is None:
            db.add(
                User(
                    username=settings.admin_username,
                    password_hash=hash_password(settings.admin_password),
                    role="admin",
                    account_status="active",
                    is_active=True,
                )
            )
            db.commit()
            logger.info("Seeded initial administrator account '%s'.", settings.admin_username)
        else:
            # Preserve existing admin password_hash and ensure admin role remains intact
            if existing_admin.role != "admin":
                existing_admin.role = "admin"
                db.commit()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db_and_seed()
    logger.info(
        "CloudPulse V2 backend started (env=%s, region=%s, cognito_enabled=%s).",
        settings.app_env,
        settings.aws_region,
        settings.cognito_enabled,
    )
    yield
    logger.info("CloudPulse V2 backend shutting down.")


app = FastAPI(
    title="CloudPulse V2 API",
    description="Multi-Tenant AWS Resource Intelligence & Cost Optimization Platform API",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(_: Request, exc: Exception):
    logger.exception("Unhandled server exception: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected internal server error occurred."},
    )


app.include_router(health.router, prefix="/api")
app.include_router(auth.router, prefix="/api")
app.include_router(connections.router, prefix="/api")
app.include_router(account.router, prefix="/api")
app.include_router(resources.router, prefix="/api")
app.include_router(metrics.router, prefix="/api")
app.include_router(costs.router, prefix="/api")
app.include_router(recommendations.router, prefix="/api")
app.include_router(simulator.router, prefix="/api")
app.include_router(budgets.router, prefix="/api")
app.include_router(architectures.router, prefix="/api")
app.include_router(bill_detective.router, prefix="/api")
app.include_router(admin.router, prefix="/api")
