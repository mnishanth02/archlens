"""
Unit tests for fail-fast startup validation.

Tests Settings validators directly to prove invalid configuration is rejected
at startup.  Each test overrides only the field under test and sets valid
values for all other required fields.

NOTE: get_settings() uses @lru_cache(maxsize=1).  The autouse fixture clears
the cache before and after every test to prevent inter-test leakage.
"""
from __future__ import annotations

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from archlens.core.config import Settings, get_settings


# ---------------------------------------------------------------------------
# Cache management
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def clear_settings_cache() -> None:  # type: ignore[return]
    get_settings.cache_clear()
    yield  # type: ignore[misc]
    get_settings.cache_clear()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _set_valid_env(monkeypatch: pytest.MonkeyPatch, *, valid_key: str) -> None:
    """Populate all required env vars with known-good values."""
    monkeypatch.setenv("ARCHLENS_DB_URL", "postgresql+asyncpg://localhost:5432/test")
    monkeypatch.setenv(
        "ARCHLENS_MIGRATION_DB_URL", "postgresql+psycopg2://localhost:5432/test"
    )
    monkeypatch.setenv("ARCHLENS_APP_TOKEN", "valid-token-not-a-placeholder-xyz")
    monkeypatch.setenv("ARCHLENS_SETTINGS_ENCRYPTION_KEY", valid_key)


# ---------------------------------------------------------------------------
# Token validation tests
# ---------------------------------------------------------------------------


def test_missing_token_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    """Empty APP_TOKEN must fail at Settings construction."""
    valid_key = Fernet.generate_key().decode()
    _set_valid_env(monkeypatch, valid_key=valid_key)
    monkeypatch.setenv("ARCHLENS_APP_TOKEN", "")
    with pytest.raises(ValidationError):
        Settings()


def test_placeholder_token_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    """Literal placeholder string must be rejected with a helpful message."""
    valid_key = Fernet.generate_key().decode()
    _set_valid_env(monkeypatch, valid_key=valid_key)
    monkeypatch.setenv("ARCHLENS_APP_TOKEN", "replace-with-a-long-random-token")
    with pytest.raises(ValidationError) as exc_info:
        Settings()
    assert "replaced" in str(exc_info.value).lower()


def test_valid_token_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    """A non-placeholder, non-empty token must pass validation."""
    valid_key = Fernet.generate_key().decode()
    _set_valid_env(monkeypatch, valid_key=valid_key)
    monkeypatch.setenv("ARCHLENS_APP_TOKEN", "my-unique-secure-runtime-token-abc")
    settings = Settings()
    assert settings.app_token.get_secret_value() == "my-unique-secure-runtime-token-abc"


def test_token_error_message_content(monkeypatch: pytest.MonkeyPatch) -> None:
    """ValidationError message must hint that the placeholder needs replacement."""
    valid_key = Fernet.generate_key().decode()
    _set_valid_env(monkeypatch, valid_key=valid_key)
    monkeypatch.setenv("ARCHLENS_APP_TOKEN", "replace-with-a-long-random-token")
    with pytest.raises(ValidationError) as exc_info:
        Settings()
    error_text = str(exc_info.value).lower()
    assert any(keyword in error_text for keyword in ("replaced", "replace", "placeholder"))


# ---------------------------------------------------------------------------
# Encryption key validation tests
# ---------------------------------------------------------------------------


def test_example_encryption_key_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    """Known example/documentation key must be rejected."""
    valid_key = Fernet.generate_key().decode()
    _set_valid_env(monkeypatch, valid_key=valid_key)
    monkeypatch.setenv(
        "ARCHLENS_SETTINGS_ENCRYPTION_KEY",
        "txIn4GHQRIhKtLXMn9cY27zaliE9Ly76qaR21MHzBNM=",
    )
    with pytest.raises(ValidationError):
        Settings()


def test_invalid_fernet_key_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    """Non-Fernet garbage must raise ValidationError mentioning 'Invalid Fernet key'."""
    valid_key = Fernet.generate_key().decode()
    _set_valid_env(monkeypatch, valid_key=valid_key)
    monkeypatch.setenv("ARCHLENS_SETTINGS_ENCRYPTION_KEY", "not-a-valid-base64-fernet-key!!!")
    with pytest.raises(ValidationError) as exc_info:
        Settings()
    assert "invalid fernet key" in str(exc_info.value).lower()


def test_valid_fernet_key_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    """A freshly generated Fernet key must pass validation."""
    valid_key = Fernet.generate_key().decode()
    _set_valid_env(monkeypatch, valid_key=valid_key)
    settings = Settings()
    assert settings.settings_encryption_key.get_secret_value() == valid_key


def test_encryption_key_error_suggests_command(monkeypatch: pytest.MonkeyPatch) -> None:
    """When the example key is used, the error message must contain a keygen hint."""
    valid_key = Fernet.generate_key().decode()
    _set_valid_env(monkeypatch, valid_key=valid_key)
    monkeypatch.setenv(
        "ARCHLENS_SETTINGS_ENCRYPTION_KEY",
        "txIn4GHQRIhKtLXMn9cY27zaliE9Ly76qaR21MHzBNM=",
    )
    with pytest.raises(ValidationError) as exc_info:
        Settings()
    # Validator embeds a 'Fernet.generate_key()' snippet in the error message
    assert "Fernet.generate_key()" in str(exc_info.value)
