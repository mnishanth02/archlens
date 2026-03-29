"""
Centralized runtime configuration using pydantic-settings.

All settings are loaded from environment variables with the ARCHLENS_ prefix.
Fail-fast validation ensures invalid config is caught at startup.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ARCHLENS_",
        case_sensitive=False,
        extra="ignore",
    )

    db_url: str = Field(..., alias="DB_URL")
    migration_db_url: str = Field(..., alias="MIGRATION_DB_URL")
    app_token: SecretStr = Field(..., alias="APP_TOKEN")
    settings_encryption_key: SecretStr = Field(..., alias="SETTINGS_ENCRYPTION_KEY")

    log_level: Literal["CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"] = Field(
        default="INFO",
        alias="LOG_LEVEL",
    )
    workdir: Path = Field(default=Path("/app/repo_work"), alias="WORKDIR")

    bitbucket_base_url: str | None = Field(default=None, alias="BITBUCKET_BASE_URL")
    bitbucket_username: str | None = Field(default=None, alias="BITBUCKET_USERNAME")
    bitbucket_pat: SecretStr | None = Field(default=None, alias="BITBUCKET_PAT")
    bitbucket_verify_ssl: bool = Field(default=True, alias="BITBUCKET_VERIFY_SSL")

    scan_schedule_cron: str | None = Field(default=None, alias="SCAN_SCHEDULE_CRON")

    worker_heartbeat_interval_sec: int = Field(
        default=60,
        alias="WORKER_HEARTBEAT_INTERVAL_SEC",
        ge=1,
    )
    ready_heartbeat_ttl_sec: int = Field(
        default=90,
        alias="READY_HEARTBEAT_TTL_SEC",
        ge=1,
    )
    copilot_enabled: bool = Field(default=False, alias="COPILOT_ENABLED")

    cors_allow_origins: list[str] = Field(default=["*"], alias="CORS_ALLOW_ORIGINS")

    @field_validator("app_token")
    @classmethod
    def validate_app_token(cls, value: SecretStr) -> SecretStr:
        raw_value = value.get_secret_value().strip()
        if not raw_value:
            raise ValueError("ARCHLENS_APP_TOKEN must not be empty")
        if raw_value == "replace-with-a-long-random-token":
            raise ValueError("ARCHLENS_APP_TOKEN must be replaced before startup")
        return value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
