"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Runtime settings for CloudPulse backend."""

    model_config = SettingsConfigDict(
        env_file=(str(BASE_DIR.parent / ".env"), str(BASE_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "CloudPulse"
    app_env: str = "development"
    debug: bool = False
    host: str = "127.0.0.1"
    port: int = 8000

    # Authentication
    secret_key: str = "dev-only-change-before-production-deployment-key"
    admin_username: str = "admin"
    admin_password: str = "CloudPulse@2026!"
    access_token_expire_minutes: int = 480
    jwt_algorithm: str = "HS256"

    # CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Database (SQLite initially, PostgreSQL-compatible via SQLAlchemy)
    database_url: str = f"sqlite:///{(BASE_DIR / 'data' / 'cloudpulse.db').as_posix()}"

    # AWS
    aws_region: str = "ap-south-1"
    aws_profile: str = ""
    cost_explorer_cache_ttl_seconds: int = 21600
    cloudwatch_cache_ttl_seconds: int = 300
    discovery_cache_ttl_seconds: int = 300

    # Budget reference (used only as configured target reference; live AWS Budgets queried when allowed)
    monthly_budget_usd: float = 5.0

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
