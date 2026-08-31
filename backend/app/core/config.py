"""
app/core/config.py
~~~~~~~~~~~~~~~~~~
Central configuration via pydantic-settings.
All values are read from environment variables / .env file.
Access anywhere in the app:  from app.core.config import settings
"""

from functools import lru_cache
from typing import List

from pydantic import AnyHttpUrl, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application-wide settings.
    Pydantic-settings reads values in priority order:
      1. Real environment variables
      2. .env file
      3. Default values defined here
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,       # DATABASE_URL and database_url both work
        extra="ignore",             # silently ignore unknown env vars
    )

    # ── Application ───────────────────────────────────────────────────────────
    APP_NAME: str = "Academic ERP System"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "development"   # development | staging | production
    DEBUG: bool = True

    # Secret key for JWT signing — MUST be overridden in production
    SECRET_KEY: str = "INSECURE_DEFAULT_CHANGE_ME"

    # Comma-separated origins accepted as CORS; parsed to a list by validator
    ALLOWED_ORIGINS: str = "http://localhost:3000"

    @field_validator("SECRET_KEY")
    @classmethod
    def secret_key_must_not_be_default(cls, v: str) -> str:
        if v == "INSECURE_DEFAULT_CHANGE_ME":
            import warnings
            warnings.warn(
                "SECRET_KEY is still the insecure default. "
                "Set a real value in .env before deploying.",
                stacklevel=2,
            )
        return v

    def get_allowed_origins(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    # ── PostgreSQL ────────────────────────────────────────────────────────────
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "erp_user"
    POSTGRES_PASSWORD: str = "password"
    POSTGRES_DB: str = "academic_erp"

    # Async URL used by SQLAlchemy + asyncpg (main application)
    DATABASE_URL: str = (
        "postgresql+asyncpg://erp_user:password@localhost:5432/academic_erp"
    )

    # Sync URL used by Alembic migrations
    DATABASE_SYNC_URL: str = (
        "postgresql+psycopg2://erp_user:password@localhost:5432/academic_erp"
    )

    # ── Connection pool ───────────────────────────────────────────────────────
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_TIMEOUT: int = 30
    DB_POOL_RECYCLE: int = 1800    # seconds — recycle long-lived connections
    DB_POOL_PRE_PING: bool = True  # issue SELECT 1 before handing out connection

    # ── Redis / Celery ────────────────────────────────────────────────────────
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"

    # ── JWT ───────────────────────────────────────────────────────────────────
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # ── File storage ──────────────────────────────────────────────────────────
    STORAGE_TYPE: str = "local"
    STORAGE_LOCAL_PATH: str = "/var/erp/uploads"

    # ── College identity (PDF headers) ────────────────────────────────────────
    COLLEGE_NAME: str = "Example College of Engineering & Technology"
    COLLEGE_ADDRESS: str = "GT Road, Ludhiana, Punjab - 141001"
    COLLEGE_PHONE: str = "+91-161-XXXXXXX"
    COLLEGE_EMAIL: str = "info@college.edu"
    COLLEGE_WEBSITE: str = "https://www.college.edu"
    COLLEGE_LOGO_PATH: str = "app/static/logo.png"

    # ── SMTP ──────────────────────────────────────────────────────────────────
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_TLS: bool = True

    # ── Derived helpers ───────────────────────────────────────────────────────
    @property
    def is_production(self) -> bool:
        return self.APP_ENV.lower() == "production"

    @property
    def is_development(self) -> bool:
        return self.APP_ENV.lower() == "development"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """
    Return a cached Settings singleton.
    Use this function as a FastAPI dependency:
        from app.core.config import get_settings
        settings: Settings = Depends(get_settings)
    Or import the pre-built instance directly:
        from app.core.config import settings
    """
    return Settings()


# Pre-built singleton — import this throughout the codebase
settings: Settings = get_settings()