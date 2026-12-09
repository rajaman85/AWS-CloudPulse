"""FastAPI application entrypoint for CloudPulse."""

from contextlib import asynccontextmanager
import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import (
    account,
    auth,
    budgets,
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
from app.db.database import Base, SessionLocal, engine
from app.db.models import User


settings = get_settings()
log_path = Path(__file__).resolve().parents[1] / "logs" / "cloudpulse.log"
logger = setup_logging(debug=settings.debug, log_file=log_path)


def init_db_and_seed() -> None:
    """Create database tables and seed default admin account if empty."""
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.username == settings.admin_username).first()
        if existing is None:
            db.add(
                User(
                    username=settings.admin_username,
                    password_hash=hash_password(settings.admin_password),
                    role="admin",
                    is_active=True,
                )
            )
            db.commit()
            logger.info("Seeded initial dashboard user '%s'.", settings.admin_username)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db_and_seed()
    logger.info("CloudPulse backend started (env=%s, region=%s).", settings.app_env, settings.aws_region)
    yield
    logger.info("CloudPulse backend shutting down.")


app = FastAPI(
    title="CloudPulse API",
    description="AWS Resource Intelligence & Cost Optimization Platform API",
    version="1.0.0",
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
app.include_router(account.router, prefix="/api")
app.include_router(resources.router, prefix="/api")
app.include_router(metrics.router, prefix="/api")
app.include_router(costs.router, prefix="/api")
app.include_router(recommendations.router, prefix="/api")
app.include_router(simulator.router, prefix="/api")
app.include_router(budgets.router, prefix="/api")
