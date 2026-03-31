"""
Centralized runtime configuration using pydantic-settings.

All settings are loaded from environment variables with the ARCHLENS_ prefix.
Fail-fast validation ensures invalid config is caught at startup.

NOTE: In pydantic-settings v2, Field(alias=...) does NOT influence env-var
lookup — pydantic-settings resolves env vars from the Python field name
(snake_case) plus the configured prefix.  The correct env vars are therefore:
  ARCHLENS_DB_URL, ARCHLENS_MIGRATION_DB_URL, ARCHLENS_APP_TOKEN, etc.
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

    db_url: str
    migration_db_url: str
    app_token: SecretStr
    settings_encryption_key: SecretStr

    log_level: Literal["CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"] = Field(
        default="INFO",
    )
    workdir: Path = Field(default=Path("/app/repo_work"))

    bitbucket_base_url: str | None = None
    bitbucket_username: str | None = None
    bitbucket_pat: SecretStr | None = None
    bitbucket_verify_ssl: bool = True

    allow_private_urls: bool = False

    scan_schedule_cron: str | None = None

    worker_heartbeat_interval_sec: int = Field(default=60, ge=1)
    ready_heartbeat_ttl_sec: int = Field(default=90, ge=1)
    copilot_enabled: bool = False

    cors_allow_origins: list[str] = Field(default=[])

    @field_validator("app_token")
    @classmethod
    def validate_app_token(cls, value: SecretStr) -> SecretStr:
        raw_value = value.get_secret_value().strip()
        if not raw_value:
            raise ValueError("ARCHLENS_APP_TOKEN must not be empty")
        if raw_value == "replace-with-a-long-random-token":
            raise ValueError("ARCHLENS_APP_TOKEN must be replaced before startup")
        return value

    @field_validator("settings_encryption_key")
    @classmethod
    def validate_encryption_key(cls, value: SecretStr) -> SecretStr:
        known_example = "txIn4GHQRIhKtLXMn9cY27zaliE9Ly76qaR21MHzBNM="
        raw_value = value.get_secret_value().strip()
        if raw_value == known_example:
            command = (
                "python -c 'from cryptography.fernet import Fernet; "
                "print(Fernet.generate_key().decode())'"
            )
            raise ValueError(
                "Default encryption key detected. Generate a new one with: "
                f"{command}"
            )

        from cryptography.fernet import Fernet

        try:
            Fernet(raw_value)
        except Exception as exc:
            raise ValueError(f"Invalid Fernet key: {exc}") from exc
        return value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
