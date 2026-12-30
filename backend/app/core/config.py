"""Application configuration loaded from environment variables."""
from __future__ import annotations

import os
from functools import lru_cache
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    APP_ENV: str = "development"
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    APP_DEBUG: bool = True
    APP_VERSION: str = "0.1.0"
    APP_NAME: str = "PHANTOM"

    # Security
    SECRET_KEY: str = "CHANGE-THIS-IN-PRODUCTION"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://phantom:phantom@localhost:5432/phantom"
    DATABASE_POOL_SIZE: int = 10
    DATABASE_MAX_OVERFLOW: int = 20

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # CORS
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000"

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    # Infrastructure
    PHANTOM_INFRA_PROVIDER: str = "mock"
    VIRTAX_API: str = ""
    VIRTAX_API_KEY: str = ""

    # Decoy fork feature (PHANTOM_DECOY_FORK=true enables per-attacker private copies)
    # Only web_app and api_server decoys are forked; SSH is unchanged.
    PHANTOM_DECOY_FORK: bool = False
    # Number of warm forks kept ready per environment (refilled in the background)
    DECOY_FORK_POOL_SIZE: int = 2
    # Hard cap: total live fork machines per environment at any one time
    DECOY_FORK_MAX: int = 10
    # Minutes a session may be idle before it expires and the address is re-admitted
    DECOY_SESSION_IDLE_MINUTES: int = 30
    # Maximum number of session activity records kept per session (flood protection)
    DECOY_MAX_ACTIVITY: int = 1000

    # AI
    AI_PROVIDER: str = "rule_based"
    # Options: rule_based | openai | claude | openrouter
    AI_API_KEY: str = ""
    AI_MODEL: str = "gpt-4o"
    # OpenAI default; for Claude use e.g. claude-3-5-sonnet-20241022
    # For OpenRouter use e.g. openai/gpt-4o or anthropic/claude-3-5-sonnet
    AI_BASE_URL: str = ""
    # Leave blank to use provider default; set for OpenRouter (https://openrouter.ai/api/v1)
    # or Anthropic-compatible proxies

    # File storage
    UPLOAD_DIR: str = "./uploads"
    MAX_UPLOAD_SIZE_MB: int = 50
    ALLOWED_EXTENSIONS: str = "exe,dll,pdf,doc,docx,js,py,sh,bat,ps1,zip,tar,gz"

    @property
    def allowed_extensions_set(self) -> set:
        return {e.strip().lower() for e in self.ALLOWED_EXTENSIONS.split(",") if e.strip()}

    # Rate limiting
    RATE_LIMIT_PER_MINUTE: int = 120

    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "json"

    @field_validator("SECRET_KEY")
    @classmethod
    def secret_key_must_be_set(cls, v: str) -> str:
        if v == "CHANGE-THIS-IN-PRODUCTION" and os.getenv("APP_ENV", "development") == "production":
            raise ValueError("SECRET_KEY must be set in production")
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
