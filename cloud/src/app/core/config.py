from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

CLOUD_ROOT = Path(__file__).resolve().parents[3]
PROJECT_ROOT = CLOUD_ROOT.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables and the root .env."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "sysu-info-hub"
    environment: str = "development"
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    sql_echo: bool = False

    database_url: str = "sqlite+aiosqlite:///./sysu_info_hub.db"

    agent_api_keys: str = "dev-agent-key-change-me"
    jwt_secret: SecretStr = SecretStr("dev-only-change-me-to-a-long-random-value")
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=1440, gt=0)
    device_token_expire_minutes: int = Field(default=525_600, gt=0, le=5_256_000)

    @field_validator("api_v1_prefix")
    @classmethod
    def normalize_api_prefix(cls, value: str) -> str:
        if not value.startswith("/"):
            raise ValueError("API_V1_PREFIX must start with '/'")
        return value.rstrip("/") or "/"

    @field_validator("database_url")
    @classmethod
    def require_async_database_driver(cls, value: str) -> str:
        allowed_prefixes = ("sqlite+aiosqlite://", "postgresql+asyncpg://")
        if not value.startswith(allowed_prefixes):
            raise ValueError(
                "DATABASE_URL must use an async driver: "
                "sqlite+aiosqlite:// or postgresql+asyncpg://"
            )
        return value

    @property
    def agent_api_key_set(self) -> frozenset[str]:
        return frozenset(
            key.strip() for key in self.agent_api_keys.split(",") if key.strip()
        )

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]


@lru_cache
def get_settings() -> Settings:
    return Settings()
