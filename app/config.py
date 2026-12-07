"""Application configuration using Pydantic Settings."""

from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment."""

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }

    # Environment
    app_env: Literal["local", "development", "staging", "production"] = Field(
        default="local", alias="APP_ENV"
    )
    api_prefix: str = Field(default="/api/v1", alias="API_PREFIX")

    # Database
    database_url: str = Field(alias="DATABASE_URL")

    # Redis
    redis_url: str = Field(alias="REDIS_URL")

    # OpenAI
    openai_api_key: str = Field(alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4o-mini", alias="OPENAI_MODEL")
    openai_timeout_seconds: int = Field(default=30, alias="OPENAI_TIMEOUT_SECONDS")
    openai_max_tool_rounds: int = Field(default=5, alias="OPENAI_MAX_TOOL_ROUNDS")

    # JWT Authentication. Local mode signs tokens with JWT_SECRET.
    jwt_issuer: str = Field(default="doctor-assistant-local", alias="JWT_ISSUER")
    jwt_audience: str = Field(default="doctor-assistant-api", alias="JWT_AUDIENCE")
    jwt_jwks_url: str = Field(default="", alias="JWT_JWKS_URL")
    jwt_secret: str = Field(alias="JWT_SECRET", min_length=16)

    # Application
    default_timezone: str = Field(default="UTC", alias="DEFAULT_TIMEZONE")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(
        default="INFO", alias="LOG_LEVEL"
    )

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, v: str) -> str:
        if not v.startswith(("postgresql+", "postgresql+asyncpg", "postgresql:")):
            msg = "DATABASE_URL must be a valid PostgreSQL URL"
            raise ValueError(msg)
        return v

    @field_validator("redis_url")
    @classmethod
    def validate_redis_url(cls, v: str) -> str:
        if not v.startswith(("redis://", "rediss://")):
            msg = "REDIS_URL must be a valid Redis URL"
            raise ValueError(msg)
        return v


settings = Settings()  # type: ignore[assignment]
