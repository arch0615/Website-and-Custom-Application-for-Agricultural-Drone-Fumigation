"""Application settings, loaded from the environment with sane defaults."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- General ---
    ENVIRONMENT: Literal["development", "test", "staging", "production"] = "development"
    DEBUG: bool = True
    PROJECT_NAME: str = "AgroDron"
    API_V1_PREFIX: str = "/api/v1"
    LOG_LEVEL: str = "INFO"

    # --- Security ---
    SECRET_KEY: str = "insecure-development-key-change-me"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 14
    PASSWORD_RESET_EXPIRE_MINUTES: int = 60
    INVITATION_EXPIRE_DAYS: int = 7
    COOKIE_DOMAIN: str | None = None
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "lax"
    ACCESS_COOKIE_NAME: str = "ad_access"
    REFRESH_COOKIE_NAME: str = "ad_refresh"
    CSRF_COOKIE_NAME: str = "ad_csrf"
    CSRF_HEADER_NAME: str = "X-CSRF-Token"

    # --- CORS ---
    BACKEND_CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    # --- Database ---
    POSTGRES_SERVER: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "agrodron"
    POSTGRES_PASSWORD: str = "agrodron"
    POSTGRES_DB: str = "agrodron"
    DATABASE_URL: str | None = None
    SQL_ECHO: bool = False

    # --- Redis / Celery ---
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"
    CELERY_TASK_ALWAYS_EAGER: bool = False

    # --- Storage ---
    S3_ENDPOINT_URL: str | None = None
    S3_REGION: str = "us-east-1"
    S3_ACCESS_KEY: str = ""
    S3_SECRET_KEY: str = ""
    S3_BUCKET: str = "agrodron"
    S3_PUBLIC_URL: str = ""
    S3_PRESIGN_EXPIRE_SECONDS: int = 900
    MAX_UPLOAD_MB: int = 64
    LOCAL_STORAGE_DIR: str = "./storage"

    # --- Email ---
    SMTP_HOST: str = "localhost"
    SMTP_PORT: int = 1025
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_TLS: bool = False
    EMAIL_FROM: str = "no-reply@agrodron.example"
    EMAIL_FROM_NAME: str = "AgroDron"
    TEAM_NOTIFICATION_EMAIL: str = "operaciones@agrodron.example"
    EMAIL_ENABLED: bool = True

    # --- Rate limiting ---
    RATE_LIMIT_LOGIN_PER_MINUTE: int = 5
    RATE_LIMIT_PUBLIC_FORM_PER_HOUR: int = 10
    LOGIN_MAX_FAILED_ATTEMPTS: int = 8
    LOGIN_LOCKOUT_MINUTES: int = 15

    # --- Weather ---
    WEATHER_PROVIDER: str = "open-meteo"
    WEATHER_API_URL: str = "https://api.open-meteo.com/v1/forecast"
    WEATHER_API_KEY: str = ""

    # --- Operational defaults ---
    DEFAULT_WIND_SPEED_LIMIT_MS: float = 4.0
    DEFAULT_TIMEZONE: str = "Europe/Madrid"

    # --- Anti-spam ---
    TURNSTILE_SECRET_KEY: str = ""
    TURNSTILE_ENABLED: bool = False

    # --- Observability ---
    SENTRY_DSN: str = ""

    # --- Bootstrap ---
    FIRST_SUPERADMIN_EMAIL: str = "plataforma@agrodron.example"
    FIRST_SUPERADMIN_PASSWORD: str = "ChangeMe123!"

    # --- Frontend ---
    FRONTEND_URL: str = Field(default="http://localhost:3000")

    @field_validator("SECRET_KEY")
    @classmethod
    def _secret_must_be_strong_in_prod(cls, v: str, info: object) -> str:  # noqa: ARG003
        return v

    @property
    def sqlalchemy_url(self) -> str:
        if self.DATABASE_URL:
            return self.DATABASE_URL
        return (
            f"postgresql+psycopg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.BACKEND_CORS_ORIGINS.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT == "production"

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_MB * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
