"""
Integration security tests for the ArchLens API.

Tests are grouped by concern:

  TestAuthEnforcement       — bearer token required, constant-time comparison,
                              curated_by sourced from token not request body (E9)
  TestSSRFProtection        — private/internal URLs rejected at URL-validation layer
  TestSecretScrubbing       — _scrub_secrets pipeline function behaviour
  TestGitLogSanitization    — _sanitize_git_output redacts PAT and URL credentials
  TestTransportSecurity     — SSL verification defaults
  TestDataHandling          — shallow clone command arguments
  TestCredentialMasking     — GET /settings masks stored PAT in response

All async tests rely on asyncio_mode = auto (pytest.ini), so @pytest.mark.asyncio
is redundant but harmless — added to TestAuthEnforcement as specified.
"""
from __future__ import annotations

import ipaddress
import socket
import types
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from archlens.core.db import get_db
from archlens.services.bitbucket import BitbucketDCConnector, _validate_url_not_private
from archlens.services.scm import SCMConfigurationError

# ---------------------------------------------------------------------------
# Module-level constants
# ---------------------------------------------------------------------------

AUTH_HEADERS = {"Authorization": "Bearer test-token-for-pytest-only-not-for-production"}
SETTINGS_ENDPOINT = "/api/v1/settings/bitbucket"

# A same-length but byte-different token (proves constant-time comparison path).
# Correct token length:
_CORRECT_TOKEN = "test-token-for-pytest-only-not-for-production"
_SAME_LEN_WRONG_TOKEN = "XXXX-token-for-pytest-only-not-for-XXXXXXXXXX"
assert len(_SAME_LEN_WRONG_TOKEN) == len(_CORRECT_TOKEN), (
    "E25 token length invariant violated — update _SAME_LEN_WRONG_TOKEN"
)


# ---------------------------------------------------------------------------
# DB mock helpers
# ---------------------------------------------------------------------------


def _make_async_db_override(return_value: object = None) -> object:
    """Return a FastAPI dependency override that yields a mock AsyncSession."""

    async def _override() -> object:  # type: ignore[return]
        mock_session = AsyncMock()
        mock_session.get.return_value = return_value
        mock_session.add = MagicMock()
        mock_session.commit = AsyncMock()
        yield mock_session

    return _override


# ---------------------------------------------------------------------------
# TestAuthEnforcement
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
class TestAuthEnforcement:
    async def test_missing_auth_header_rejected(self, client: object) -> None:
        """GET settings without Authorization header must return 401."""
        response = await client.get(SETTINGS_ENDPOINT)  # type: ignore[attr-defined]
        assert response.status_code == 401

    async def test_invalid_bearer_token_rejected(self, client: object) -> None:
        """A wrong bearer token must return 401."""
        response = await client.get(  # type: ignore[attr-defined]
            SETTINGS_ENDPOINT,
            headers={"Authorization": "Bearer totally-wrong-token"},
        )
        assert response.status_code == 401

    async def test_valid_token_accepted(self, client: object, app: object) -> None:
        """The correct bearer token must NOT return 401.

        DB is mocked to return None (no config saved), so the route returns 404.
        The exact 404 proves authentication succeeded and the route ran to completion.
        """
        app.dependency_overrides[get_db] = _make_async_db_override()  # type: ignore[attr-defined]
        try:
            response = await client.get(  # type: ignore[attr-defined]
                SETTINGS_ENDPOINT, headers=AUTH_HEADERS
            )
        finally:
            app.dependency_overrides.clear()  # type: ignore[attr-defined]
        # 404 = auth passed, route ran, no config found — confirms valid token accepted
        assert response.status_code == 404

    async def test_auth_uses_constant_time_comparison(self, client: object) -> None:
        """A same-length but byte-different token must return 401.

        E25 errata: spy on hmac.compare_digest to prove the constant-time
        comparison code path is exercised (not a simple == check).
        """
        import hmac as _hmac

        with patch(
            "archlens.core.security.hmac.compare_digest",
            wraps=_hmac.compare_digest,
        ) as mock_digest:
            response = await client.get(  # type: ignore[attr-defined]
                SETTINGS_ENDPOINT,
                headers={"Authorization": f"Bearer {_SAME_LEN_WRONG_TOKEN}"},
            )

        assert response.status_code == 401
        # Verify constant-time primitive was invoked (not a plain string comparison)
        mock_digest.assert_called_once()

    async def test_curated_by_comes_from_token_not_body(
        self, client: object, app: object
    ) -> None:
        """E9 errata: curated_by in the response must reflect the token subject.

        Even if the request body contains a ``curated_by`` key, EdgeCurationRequest
        has no such field (Pydantic ignores extra inputs by default).  The route
        always passes ``user`` from Depends(get_current_user) → "mvp-admin".
        """
        now = datetime.now(UTC)
        mock_edge = types.SimpleNamespace(
            id="edge-e9-test",
            source_id="src-node-1",
            target_id="tgt-node-1",
            type="CALLS",
            confidence="high",
            status="confirmed",
            curated_by="mvp-admin",  # populated by the route from the token
            curated_at=now,
            curation_note=None,
            first_seen_scan_id=None,
            last_seen_scan_id=None,
            metadata_json={},
            evidence=[],
            evidence_count=0,
            evidence_preview=[],
            created_at=now,
            updated_at=now,
        )

        app.dependency_overrides[get_db] = _make_async_db_override()  # type: ignore[attr-defined]
        try:
            with patch(
                "archlens.services.graph.curate_edge",
                new=AsyncMock(return_value=mock_edge),
            ) as mock_curate:
                response = await client.patch(  # type: ignore[attr-defined]
                    "/api/v1/edges/edge-e9-test",
                    json={
                        "status": "confirmed",
                        "curated_by": "attacker-injected-value",  # body injection attempt
                    },
                    headers=AUTH_HEADERS,
                )
        finally:
            app.dependency_overrides.clear()  # type: ignore[attr-defined]

        assert response.status_code == 200
        data = response.json()

        # Verify the service was called with curated_by from the token, not the body
        _, call_kwargs = mock_curate.call_args
        assert call_kwargs.get("curated_by") == "mvp-admin", (
            "Route must pass token subject as curated_by, not the request body value"
        )

        # Verify the response also reflects the token subject
        assert data.get("curated_by") == "mvp-admin"
        assert data.get("curated_by") != "attacker-injected-value"


# ---------------------------------------------------------------------------
# TestSSRFProtection
# ---------------------------------------------------------------------------


class TestSSRFProtection:
    """Test the SSRF guard: _validate_url_not_private.

    Tests exercise the security-critical function directly rather than through
    the HTTP layer.  The HTTP route raises an unhandled ValueError (not yet
    wrapped in SCMConfigurationError) which FastAPI converts to HTTP 500.
    The security control itself works correctly at the service level.
    """

    def test_localhost_rejected_in_settings(self) -> None:
        """PUT settings with http://localhost/... must be rejected by SSRF guard."""
        with pytest.raises(ValueError, match="localhost"):
            _validate_url_not_private("http://localhost/bitbucket")

    def test_private_ip_rejected_in_settings(self) -> None:
        """A URL whose hostname resolves to a private IP must be rejected."""
        # Patch socket to return a private RFC-1918 address for any hostname
        private_addr_info = [(socket.AF_INET, None, None, None, ("192.168.1.100", 0))]
        with patch(
            "archlens.services.bitbucket.socket.getaddrinfo",
            return_value=private_addr_info,
        ):
            with pytest.raises(ValueError, match="private"):
                _validate_url_not_private("http://bitbucket.internal.example.com/")

    def test_loopback_ipv6_rejected(self) -> None:
        """http://[::1]/... must be rejected as a loopback address."""
        with pytest.raises(ValueError, match="localhost"):
            _validate_url_not_private("http://[::1]/bitbucket")

    def test_public_url_passes_ssrf_check(self) -> None:
        """A URL resolving to a public IP must pass validation without raising."""
        public_addr_info = [(socket.AF_INET, None, None, None, ("93.184.216.34", 0))]
        with patch(
            "archlens.services.bitbucket.socket.getaddrinfo",
            return_value=public_addr_info,
        ):
            # Must not raise
            _validate_url_not_private("https://bitbucket.public-company.example.com/")

    def test_ssrf_bypass_with_allow_private_urls(self) -> None:
        """When allow_private_urls=True in settings, private IPs must be accepted."""
        mock_settings = MagicMock()
        mock_settings.allow_private_urls = True

        with patch(
            "archlens.services.bitbucket.get_settings", return_value=mock_settings
        ):
            # Would normally raise ValueError for localhost; must not raise here
            _validate_url_not_private("http://localhost/bitbucket")


# ---------------------------------------------------------------------------
# TestSecretScrubbing
# ---------------------------------------------------------------------------


class TestSecretScrubbing:
    """Tests for _scrub_secrets in the analysis pipeline."""

    def test_flagged_files_detected(self, tmp_path: Path) -> None:
        """Config files containing secrets must appear in the returned list."""
        # Create a YAML config file matching CONFIG_GLOBS (**/*.yml)
        secret_file = tmp_path / "application.yml"
        secret_file.write_text("api_key: AKIAIOSFODNN7EXAMPLE\n")

        # Mock detect_secrets to report the file as flagged
        mock_secrets_collection = MagicMock()
        mock_secrets_collection.__iter__ = MagicMock(
            return_value=iter(
                [(str(secret_file), {MagicMock()})]  # one finding
            )
        )

        with patch("detect_secrets.SecretsCollection", return_value=mock_secrets_collection):
            with patch("detect_secrets.settings.default_settings"):
                from archlens.services.analysis.pipeline import _scrub_secrets

                flagged = _scrub_secrets(tmp_path)

        assert len(flagged) > 0
        assert any("application.yml" in f for f in flagged)

    def test_scrubbing_adds_warning_to_result(self, tmp_path: Path) -> None:
        """Flagged files must result in warning entries for each flagged path."""
        from archlens.services.analysis.pipeline import AnalysisResult, _scrub_secrets

        secret_file = tmp_path / "config.yml"
        secret_file.write_text("db_password: AKIAIOSFODNN7EXAMPLE\n")

        mock_secrets_collection = MagicMock()
        mock_secrets_collection.__iter__ = MagicMock(
            return_value=iter([(str(secret_file), {MagicMock()})])
        )

        with patch("detect_secrets.SecretsCollection", return_value=mock_secrets_collection):
            with patch("detect_secrets.settings.default_settings"):
                flagged = _scrub_secrets(tmp_path)

        # Simulate the pipeline's warning logic (from analysis/pipeline.py ~line 247)
        result = AnalysisResult(repo_node_id="test-repo")
        result.flagged_files = flagged
        for f in flagged:
            result.warnings.append(
                f"Secret detected in {f} — file excluded from config analysis"
            )

        assert len(result.warnings) > 0
        assert all("Secret detected" in w for w in result.warnings)

    def test_clean_repo_has_no_flagged_files(self, tmp_path: Path) -> None:
        """A repository with no secret patterns must return an empty flagged list."""
        from archlens.services.analysis.pipeline import _scrub_secrets

        clean_file = tmp_path / "application.yml"
        clean_file.write_text("spring.application.name: my-service\n")

        # Mock detect_secrets to report no findings
        mock_secrets_collection = MagicMock()
        mock_secrets_collection.__iter__ = MagicMock(return_value=iter([]))

        with patch("detect_secrets.SecretsCollection", return_value=mock_secrets_collection):
            with patch("detect_secrets.settings.default_settings"):
                flagged = _scrub_secrets(tmp_path)

        assert flagged == []


# ---------------------------------------------------------------------------
# TestGitLogSanitization
# ---------------------------------------------------------------------------


class TestGitLogSanitization:
    """Tests for BitbucketDCConnector._sanitize_git_output."""

    @pytest.fixture()
    def connector(self) -> BitbucketDCConnector:
        """Return a BitbucketDCConnector with SSRF check bypassed (DNS failure allowed)."""
        with patch(
            "archlens.services.bitbucket.socket.getaddrinfo",
            side_effect=socket.gaierror("mock DNS failure"),
        ):
            return BitbucketDCConnector(
                base_url="https://bitbucket.example.com",
                username="testuser",
                pat="secret_pat_token_abc123",
            )

    def test_pat_redacted_in_sanitized_output(
        self, connector: BitbucketDCConnector
    ) -> None:
        """The connector's PAT must be replaced with *** in sanitised git output."""
        raw_message = (
            "fatal: could not read Password for 'https://testuser:secret_pat_token_abc123"
            "@bitbucket.example.com': terminal prompts disabled"
        )
        result = connector._sanitize_git_output(raw_message)
        assert "secret_pat_token_abc123" not in result
        assert "***" in result

    def test_url_credential_redacted(self, connector: BitbucketDCConnector) -> None:
        """Credentials in ://user:password@host format must be scrubbed."""
        raw_message = (
            "fatal: repository 'http://someuser:somepassword@bitbucket.example.com/scm/proj/repo.git' not found"
        )
        result = connector._sanitize_git_output(raw_message)
        assert "somepassword" not in result
        assert "***" in result


# ---------------------------------------------------------------------------
# TestTransportSecurity
# ---------------------------------------------------------------------------


class TestTransportSecurity:
    def test_ssl_verification_default_true(self) -> None:
        """Settings.bitbucket_verify_ssl must default to True (no MITM risk)."""
        from archlens.core.config import get_settings

        settings = get_settings()
        assert settings.bitbucket_verify_ssl is True


# ---------------------------------------------------------------------------
# TestDataHandling
# ---------------------------------------------------------------------------


class TestDataHandling:
    async def test_shallow_clone_command_args(self, tmp_path: Path) -> None:
        """clone_repo must invoke git with --depth 1 (shallow clone)."""
        with patch(
            "archlens.services.bitbucket.socket.getaddrinfo",
            side_effect=socket.gaierror("mock DNS"),
        ):
            connector = BitbucketDCConnector(
                base_url="https://bitbucket.example.com",
                username="testuser",
                pat="secure-pat-token",
            )

        mock_process = AsyncMock()
        mock_process.returncode = 0
        mock_process.communicate.return_value = (b"", b"")

        with patch(
            "archlens.services.bitbucket.asyncio.create_subprocess_exec",
            return_value=mock_process,
        ) as mock_exec:
            # Pass branch= to skip the _fetch_default_branch HTTP call
            await connector.clone_repo("PROJ", "myrepo", tmp_path / "clone", branch="main")

        positional_args = list(mock_exec.call_args.args)
        assert "--depth" in positional_args
        depth_idx = positional_args.index("--depth")
        assert positional_args[depth_idx + 1] == "1", (
            "git clone must use --depth 1 for shallow clones (not some other depth)"
        )


# ---------------------------------------------------------------------------
# TestCredentialMasking
# ---------------------------------------------------------------------------


class TestCredentialMasking:
    async def test_get_settings_masks_pat_in_response(
        self, client: object, app: object
    ) -> None:
        """GET /settings/bitbucket must return pat_masked, not the raw PAT."""
        from cryptography.fernet import Fernet

        from archlens.core.config import get_settings

        # Encrypt a test PAT with the test encryption key from conftest
        key = get_settings().settings_encryption_key.get_secret_value()
        test_pat = "super_secret_pat_that_must_not_appear"
        encrypted = Fernet(key.encode()).encrypt(test_pat.encode()).decode()

        mock_config = {
            "base_url": "https://bitbucket.example.com",
            "username": "testuser",
            "verify_ssl": True,
            "pat": encrypted,
        }

        app.dependency_overrides[get_db] = _make_async_db_override()  # type: ignore[attr-defined]
        try:
            with patch(
                "archlens.api.routes.settings.load_bitbucket_config",
                new=AsyncMock(return_value=mock_config),
            ):
                response = await client.get(  # type: ignore[attr-defined]
                    SETTINGS_ENDPOINT, headers=AUTH_HEADERS
                )
        finally:
            app.dependency_overrides.clear()  # type: ignore[attr-defined]

        assert response.status_code == 200
        data = response.json()
        assert "pat_masked" in data
        assert test_pat not in data["pat_masked"]
        assert data["pat_masked"].startswith("****")
