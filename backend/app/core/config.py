"""Centralized application configuration using Pydantic Settings."""

from functools import lru_cache
from typing import Annotated, Any, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_PLACEHOLDER_SECRETS = frozenset(
    {
        "replace_with_a_secure_random_secret_key",
        "replace_with_strong_postgres_password",
        "replace_with_strong_redis_password",
        "changeme",
        "secret",
    }
)


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    PROJECT_NAME: str = "Developer Social Networking Platform"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: Literal["development", "staging", "production", "test"] = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # CORS
    CORS_ORIGINS: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000"]
    )

    # Database (PostgreSQL)
    DATABASE_URL: SecretStr | None = None
    POSTGRES_USER: str = "devsocial"
    POSTGRES_PASSWORD: SecretStr | None = None
    POSTGRES_DB: str = "devsocial_db"
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = Field(default=5432, ge=1, le=65535)
    DB_POOL_SIZE: int = Field(default=10, ge=1, le=100)
    DB_MAX_OVERFLOW: int = Field(default=20, ge=0, le=100)
    DB_POOL_TIMEOUT: int = Field(default=30, ge=1, le=300)
    DB_POOL_RECYCLE: int = Field(default=1800, ge=60, le=86400)
    DB_POOL_PRE_PING: bool = True
    DB_ECHO: bool = False

    # Redis
    REDIS_URL: SecretStr | None = None
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = Field(default=6379, ge=1, le=65535)
    REDIS_PASSWORD: SecretStr | None = None
    REDIS_DB: int = Field(default=0, ge=0, le=15)
    REDIS_MAX_CONNECTIONS: int = Field(default=20, ge=1, le=200)
    REDIS_SOCKET_TIMEOUT: float = Field(default=5.0, ge=0.5, le=60.0)
    REDIS_SOCKET_CONNECT_TIMEOUT: float = Field(default=5.0, ge=0.5, le=60.0)

    # JWT & Auth Tokens
    JWT_SECRET_KEY: SecretStr | None = None
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=15, ge=1, le=1440)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, ge=1, le=90)
    EMAIL_VERIFY_TOKEN_EXPIRE_SECONDS: int = Field(default=86400, ge=60, le=604800)
    PASSWORD_RESET_TOKEN_EXPIRE_SECONDS: int = Field(default=3600, ge=60, le=86400)

    # Cookie & CSRF Transport
    REFRESH_COOKIE_NAME: str = "refresh_token"
    REFRESH_COOKIE_PATH: str = "/api/v1/auth"
    REFRESH_COOKIE_DOMAIN: str | None = None
    REFRESH_COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "lax"
    REFRESH_COOKIE_SECURE: bool | None = None
    CSRF_COOKIE_NAME: str = "csrf_token"

    # Email / SMTP
    EMAIL_PROVIDER: Literal["dev", "smtp"] = "dev"
    AUTO_VERIFY_EMAIL: bool = False
    SMTP_HOST: str = ""
    SMTP_PORT: int = Field(default=587, ge=1, le=65535)
    SMTP_USER: str = ""
    SMTP_PASSWORD: SecretStr | None = None
    SMTP_FROM_EMAIL: str = "noreply@devsocial.local"
    SMTP_USE_TLS: bool = True

    # Rate Limiting
    TRUST_PROXY_HEADERS: bool = False
    RATE_LIMIT_REGISTER_LIMIT: int = Field(default=5, ge=1)
    RATE_LIMIT_REGISTER_WINDOW: int = Field(default=300, ge=1)
    RATE_LIMIT_LOGIN_LIMIT: int = Field(default=10, ge=1)
    RATE_LIMIT_LOGIN_WINDOW: int = Field(default=300, ge=1)
    RATE_LIMIT_FORGOT_PASSWORD_LIMIT: int = Field(default=3, ge=1)
    RATE_LIMIT_FORGOT_PASSWORD_WINDOW: int = Field(default=300, ge=1)
    RATE_LIMIT_RESET_PASSWORD_LIMIT: int = Field(default=5, ge=1)
    RATE_LIMIT_RESET_PASSWORD_WINDOW: int = Field(default=300, ge=1)
    RATE_LIMIT_VERIFY_EMAIL_LIMIT: int = Field(default=10, ge=1)
    RATE_LIMIT_VERIFY_EMAIL_WINDOW: int = Field(default=300, ge=1)
    RATE_LIMIT_MEDIA_UPLOAD_LIMIT: int = Field(default=20, ge=1)
    RATE_LIMIT_MEDIA_UPLOAD_WINDOW: int = Field(default=300, ge=1)

    # Object Storage & Media Limits
    STORAGE_PROVIDER: Literal["local", "s3"] = "local"
    LOCAL_STORAGE_PATH: str = "./storage"
    LOCAL_STORAGE_BASE_URL: str = "http://localhost:8000/media"
    S3_ENDPOINT_URL: str | None = None
    S3_BUCKET_NAME: str = ""
    S3_REGION: str = "us-east-1"
    S3_ACCESS_KEY_ID: SecretStr | None = None
    S3_SECRET_ACCESS_KEY: SecretStr | None = None
    S3_PRESIGNED_URL_EXPIRE_SECONDS: int = Field(default=3600, ge=60, le=86400)
    MEDIA_MAX_FILE_SIZE_BYTES: int = Field(default=10 * 1024 * 1024, ge=1024)
    MEDIA_MAX_IMAGE_WIDTH: int = Field(default=4096, ge=1)
    MEDIA_MAX_IMAGE_HEIGHT: int = Field(default=4096, ge=1)
    MEDIA_MAX_IMAGES_PER_POST: int = Field(default=10, ge=1, le=20)

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: Any) -> list[str]:
        """Parse JSON array, comma-separated CORS origins string, or list."""
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("["):
                import json

                parsed = json.loads(stripped)
                if isinstance(parsed, list):
                    return [str(origin).strip() for origin in parsed if str(origin).strip()]
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        if isinstance(value, list):
            return [str(origin).strip() for origin in value if str(origin).strip()]
        raise ValueError("CORS_ORIGINS must be a list or comma-separated string.")

    @field_validator("API_V1_PREFIX")
    @classmethod
    def validate_api_prefix(cls, value: str) -> str:
        """Ensure API prefix starts with '/' and has no trailing slash."""
        if not value.startswith("/"):
            raise ValueError("API_V1_PREFIX must start with '/'.")
        return value.rstrip("/") or "/api/v1"

    @model_validator(mode="after")
    def validate_production_settings(self) -> "Settings":
        """Enforce strict configuration invariants in production."""
        if self.ENVIRONMENT != "production":
            return self

        if self.DEBUG:
            raise ValueError("DEBUG must be False in production.")

        if self.AUTO_VERIFY_EMAIL:
            raise ValueError("AUTO_VERIFY_EMAIL must be False in production.")

        if not self.CORS_ORIGINS or "*" in self.CORS_ORIGINS:
            raise ValueError("CORS_ORIGINS must not contain '*' or be empty in production.")

        jwt_secret = self.JWT_SECRET_KEY.get_secret_value() if self.JWT_SECRET_KEY else ""
        if len(jwt_secret) < 32 or jwt_secret in _PLACEHOLDER_SECRETS:
            raise ValueError(
                "JWT_SECRET_KEY must be at least 32 characters and not a placeholder in production."
            )

        if self.DATABASE_URL is None:
            pg_pass = (
                self.POSTGRES_PASSWORD.get_secret_value() if self.POSTGRES_PASSWORD else ""
            )
            if not pg_pass or pg_pass in _PLACEHOLDER_SECRETS:
                raise ValueError(
                    "DATABASE_URL or a non-placeholder POSTGRES_PASSWORD is required in production."
                )

        if self.REDIS_URL is None:
            redis_pass = self.REDIS_PASSWORD.get_secret_value() if self.REDIS_PASSWORD else ""
            if not redis_pass or redis_pass in _PLACEHOLDER_SECRETS:
                raise ValueError(
                    "REDIS_URL or a non-placeholder REDIS_PASSWORD is required in production."
                )

        if self.STORAGE_PROVIDER == "s3" and not self.S3_BUCKET_NAME.strip():
            raise ValueError("S3_BUCKET_NAME is required when STORAGE_PROVIDER='s3'.")

        if self.EMAIL_PROVIDER == "smtp" and not self.SMTP_HOST.strip():
            raise ValueError("SMTP_HOST is required when EMAIL_PROVIDER='smtp'.")

        return self

    @property
    def effective_database_url(self) -> str:
        """Return the configured asyncpg PostgreSQL connection URL."""
        if self.DATABASE_URL is not None:
            return self.DATABASE_URL.get_secret_value()
        password = self.POSTGRES_PASSWORD.get_secret_value() if self.POSTGRES_PASSWORD else ""
        auth = f"{self.POSTGRES_USER}:{password}" if password else self.POSTGRES_USER
        return (
            f"postgresql+asyncpg://{auth}@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}"
            f"/{self.POSTGRES_DB}"
        )

    @property
    def effective_redis_url(self) -> str:
        """Return the configured Redis connection URL."""
        if self.REDIS_URL is not None:
            return self.REDIS_URL.get_secret_value()
        password = self.REDIS_PASSWORD.get_secret_value() if self.REDIS_PASSWORD else ""
        auth = f":{password}@" if password else ""
        return f"redis://{auth}{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"

    @property
    def effective_jwt_secret(self) -> str:
        """Return the JWT signing secret (dev-only fallback when unset outside prod)."""
        if self.JWT_SECRET_KEY is not None:
            return self.JWT_SECRET_KEY.get_secret_value()
        if self.ENVIRONMENT == "production":
            raise ValueError("JWT_SECRET_KEY must be set in production.")
        return "dev-only-insecure-jwt-secret-key-do-not-use-in-prod"

    @property
    def effective_cookie_secure(self) -> bool:
        """Return whether auth cookies must have the Secure flag."""
        if self.REFRESH_COOKIE_SECURE is not None:
            return self.REFRESH_COOKIE_SECURE
        return self.ENVIRONMENT == "production"
        """Return the configured Redis connection URL."""
        if self.REDIS_URL is not None:
            return self.REDIS_URL.get_secret_value()
        password = self.REDIS_PASSWORD.get_secret_value() if self.REDIS_PASSWORD else ""
        auth = f":{password}@" if password else ""
        return f"redis://{auth}{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
