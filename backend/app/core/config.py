from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed environment configuration with zero hardcoded secrets."""

    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    APP_NAME: str = "CLOUDGUARD"
    APP_ENV: Literal["development", "staging", "production", "test"] = "development"
    APP_DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    API_V1_PREFIX: str = "/api/v1"
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"
    CORS_ORIGIN_REGEX: str | None = None

    # Security — required in non-development environments via environment variables
    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "lax"
    CREDENTIALS_ENCRYPTION_KEY: str = ""

    # Database
    DATABASE_URL: str = "postgresql+psycopg://cloudguard_app:CHANGE_ME@localhost:5432/cloudguard"
    MIGRATION_DATABASE_URL: str = ""
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20

    # Redis & Celery
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"

    # Storage
    STORAGE_BACKEND: Literal["local", "s3"] = "local"
    LOCAL_STORAGE_PATH: str = "./storage"
    MAX_CSV_UPLOAD_MB: int = 25

    # AWS
    AWS_DEFAULT_REGION: str = "us-east-1"
    AWS_EXTERNAL_ID_PREFIX: str = "cloudguard-"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @field_validator("DATABASE_URL", "MIGRATION_DATABASE_URL", mode="before")
    @classmethod
    def normalize_postgres_url(cls, v: str) -> str:
        if isinstance(v, str):
            if v.startswith("postgres://"):
                return v.replace("postgres://", "postgresql+psycopg://", 1)
            if v.startswith("postgresql://"):
                return v.replace("postgresql://", "postgresql+psycopg://", 1)
        return v

    @field_validator("API_V1_PREFIX")
    @classmethod
    def ensure_leading_slash(cls, v: str) -> str:
        if not v.startswith("/"):
            raise ValueError("API_V1_PREFIX must start with '/'")
        return v.rstrip("/")

    def validate_runtime_secrets(self) -> None:
        """Fail fast when required secrets are absent in staging/production."""
        if self.APP_ENV in ("staging", "production"):
            if len(self.JWT_SECRET_KEY) < 32 or "CHANGE_ME" in self.JWT_SECRET_KEY:
                raise RuntimeError("JWT_SECRET_KEY must be a strong secret in staging/production.")
            if (
                not self.CREDENTIALS_ENCRYPTION_KEY
                or "CHANGE_ME" in self.CREDENTIALS_ENCRYPTION_KEY
            ):
                raise RuntimeError(
                    "CREDENTIALS_ENCRYPTION_KEY must be set to a valid Fernet key in non-dev env."
                )


@lru_cache
def get_settings() -> Settings:
    return Settings()
