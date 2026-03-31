"""
Unit tests for PAT encryption/decryption and masking.

Imports _encrypt_pat, _decrypt_pat, mask_pat directly from
archlens.services.bitbucket and patches get_settings() so tests do not need a
running database or real environment variables.

Patch target: "archlens.services.bitbucket.get_settings"
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from cryptography.fernet import Fernet

from archlens.services.bitbucket import _decrypt_pat, _encrypt_pat, mask_pat
from archlens.services.scm import SCMConfigurationError


# ---------------------------------------------------------------------------
# Mock helper
# ---------------------------------------------------------------------------


def make_mock_settings(key: str) -> MagicMock:
    """Return a MagicMock that mimics settings.settings_encryption_key."""
    mock = MagicMock()
    mock.settings_encryption_key.get_secret_value.return_value = key
    return mock


# ---------------------------------------------------------------------------
# TestPatRoundTrip
# ---------------------------------------------------------------------------


class TestPatRoundTrip:
    def test_encrypt_decrypt_round_trip(self) -> None:
        """Encrypting then decrypting a PAT must return the original value."""
        key = Fernet.generate_key().decode()
        mock_settings = make_mock_settings(key)
        with patch("archlens.services.bitbucket.get_settings", return_value=mock_settings):
            encrypted = _encrypt_pat("my-secret-pat-token")
            decrypted = _decrypt_pat(encrypted)
        assert decrypted == "my-secret-pat-token"

    def test_encrypt_produces_different_ciphertext(self) -> None:
        """Two encryptions of the same plaintext must produce different ciphertexts.

        Fernet uses a random 128-bit IV, so this always holds.
        """
        key = Fernet.generate_key().decode()
        mock_settings = make_mock_settings(key)
        with patch("archlens.services.bitbucket.get_settings", return_value=mock_settings):
            ct1 = _encrypt_pat("same-pat-value")
            ct2 = _encrypt_pat("same-pat-value")
        assert ct1 != ct2

    def test_decrypt_rejects_wrong_key(self) -> None:
        """Decrypting with a different Fernet key must raise SCMConfigurationError."""
        encrypt_key = Fernet.generate_key().decode()
        decrypt_key = Fernet.generate_key().decode()
        assert encrypt_key != decrypt_key

        encrypt_settings = make_mock_settings(encrypt_key)
        with patch("archlens.services.bitbucket.get_settings", return_value=encrypt_settings):
            encrypted = _encrypt_pat("my-secret-pat")

        decrypt_settings = make_mock_settings(decrypt_key)
        with patch("archlens.services.bitbucket.get_settings", return_value=decrypt_settings):
            with pytest.raises(SCMConfigurationError):
                _decrypt_pat(encrypted)

    def test_decrypt_rejects_garbage_token(self) -> None:
        """A non-Fernet string passed to _decrypt_pat must raise SCMConfigurationError."""
        key = Fernet.generate_key().decode()
        mock_settings = make_mock_settings(key)
        with patch("archlens.services.bitbucket.get_settings", return_value=mock_settings):
            with pytest.raises(SCMConfigurationError):
                _decrypt_pat("this-is-definitely-not-a-fernet-token")


# ---------------------------------------------------------------------------
# TestPatEdgeCases
# ---------------------------------------------------------------------------


class TestPatEdgeCases:
    def test_empty_pat_raises(self) -> None:
        """Empty string PAT must be rejected before encryption."""
        key = Fernet.generate_key().decode()
        mock_settings = make_mock_settings(key)
        with patch("archlens.services.bitbucket.get_settings", return_value=mock_settings):
            with pytest.raises(SCMConfigurationError):
                _encrypt_pat("")

    def test_whitespace_only_pat_raises(self) -> None:
        """Whitespace-only PAT is effectively empty and must be rejected."""
        key = Fernet.generate_key().decode()
        mock_settings = make_mock_settings(key)
        with patch("archlens.services.bitbucket.get_settings", return_value=mock_settings):
            with pytest.raises(SCMConfigurationError):
                _encrypt_pat("   ")

    def test_pat_with_special_chars(self) -> None:
        """PATs containing '/', '+', '=' must survive an encrypt→decrypt round-trip."""
        key = Fernet.generate_key().decode()
        special_pat = "PAT/with+special=chars/1234"
        mock_settings = make_mock_settings(key)
        with patch("archlens.services.bitbucket.get_settings", return_value=mock_settings):
            encrypted = _encrypt_pat(special_pat)
            decrypted = _decrypt_pat(encrypted)
        assert decrypted == special_pat


# ---------------------------------------------------------------------------
# TestMaskPat
# ---------------------------------------------------------------------------


class TestMaskPat:
    @pytest.mark.parametrize(
        "input_pat,expected",
        [
            ("abcdef1234", "****1234"),     # normal: last 4 chars shown
            ("1234", "****1234"),           # exactly 4 chars
            ("abc", "****"),               # shorter than 4 chars → all stars
            ("", ""),                      # empty string → empty
            (None, ""),                    # None → empty
            ("  ", ""),                    # whitespace-only → empty
        ],
    )
    def test_mask_pat(self, input_pat: str | None, expected: str) -> None:
        assert mask_pat(input_pat) == expected
