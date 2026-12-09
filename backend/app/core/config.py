"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Runtime settings for CloudPulse V2 backend."""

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

    # Authentication & Cookies
    secret_key: str = "dev-only-change-before-production-deployment-key"
    admin_username: str = "admin"
    admin_password: str = "CloudPulse@2026!"
    access_token_expire_minutes: int = 480
    jwt_algorithm: str = "HS256"
    cookie_secure: bool = False

    # CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Database (SQLite initially, PostgreSQL-compatible via SQLAlchemy)
    database_url: str = f"sqlite:///{(BASE_DIR / 'data' / 'cloudpulse.db').as_posix()}"

    # AWS Platform & Cross-Account STS Settings
    aws_region: str = "ap-south-1"
    aws_profile: str = ""
    cloudpulse_platform_role_arn: str = ""
    sts_session_duration_seconds: int = 3600

    # Amazon Cognito Settings (Backend-only; client secret never sent to frontend)
    cognito_region: str = "ap-south-1"
    cognito_user_pool_id: str = ""
    cognito_app_client_id: str = ""
    cognito_app_client_secret: str = ""

    # Caching
    cost_explorer_cache_ttl_seconds: int = 21600
    cloudwatch_cache_ttl_seconds: int = 300
    discovery_cache_ttl_seconds: int = 300

    # Budget reference
    monthly_budget_usd: float = 5.0

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def cognito_enabled(self) -> bool:
        return bool(self.cognito_user_pool_id.strip() and self.cognito_app_client_id.strip())

    @property
    def cognito_issuer(self) -> str:
        return f"https://cognito-idp.{self.cognito_region}.amazonaws.com/{self.cognito_user_pool_id}"

    @property
    def cognito_jwks_url(self) -> str:
        return f"{self.cognito_issuer}/.well-known/jwks.json"


@lru_cache
def get_settings() -> Settings:
    return Settings()
