# Phase 4 — Stream B: Security Validation

> **Stream**: B (Security Validation)
> **Phase**: 4 (Production Readiness)
> **Agent model**: Claude Sonnet 4.6
> **File ownership**: `apps/api/tests/integration/test_security.py`, `apps/api/tests/unit/test_startup_guards.py`, `apps/api/tests/unit/test_encryption.py`
> **Source of truth**: `docs/development-plan.md §12` (Security Controls)
> **Dependencies**: None — all streams are parallel

---

## 1. Stream Summary

### What This Stream Does

Stream B closes the gap between *"the security controls are implemented"* and *"the security controls are proven to work by automated tests"*. Every §12 control has been correctly coded — the implementation analysis confirms this — but none of it has test coverage that exercises the control end-to-end.

This stream adds **three test files** covering six security control categories:

| Test File | Coverage Area |
|---|---|
| `tests/unit/test_startup_guards.py` | Config validation: token placeholder rejection, encryption key placeholder rejection, invalid Fernet key rejection |
| `tests/unit/test_encryption.py` | Credential management: encrypt→store→decrypt round-trip, masking behavior, wrong-key failure |
| `tests/integration/test_security.py` | All runtime controls: auth enforcement, SSRF rejection, secret scrubbing, transport defaults, git log sanitization |

### Why This Matters

Security controls that lack test coverage can break silently. A refactor of `config.py`, `bitbucket.py`, or `pipeline.py` could remove or weaken a guard without any CI failure. These tests create a regression-detection layer for:

- Startup validation logic that runs once at boot time (impossible to observe in manual tests)
- Encryption round-trips that depend on the key being consistent (can silently degrade)
- SSRF protection that requires HTTP request interception to verify
- Secret scrubbing that requires fixture files with embedded mock secrets

### What This Stream Does NOT Do

- **No source code changes** — the implementation is already correct; this stream only adds tests
- **No new runtime dependencies** — all testing tools (`respx`, `pytest-asyncio`, `cryptography`) are already in dev deps
- **No infrastructure changes** — no new CI jobs, no new Docker images

---

## 2. Security Controls Matrix

Maps each §12 control to its implementation location, its current verification status, and the test(s) that will verify it.

| §12 Control | Implementation | File | Lines | Current State | Test(s) Added |
|---|---|---|---|---|---|
| **12.1** App token required at startup | `validate_app_token` validator | `core/config.py` | 54–62 | ✅ Impl, ❌ No test | `test_startup_guards.py::test_missing_token_raises` |
| **12.1** Placeholder token rejected | `validate_app_token` validator | `core/config.py` | 57–59 | ✅ Impl, ❌ No test | `test_startup_guards.py::test_placeholder_token_raises` |
| **12.1** Constant-time auth comparison | `hmac.compare_digest` | `core/security.py` | 29 | ✅ Impl, ❌ No test | `test_security.py::TestAuthEnforcement::test_invalid_token_rejected` |
| **12.1** Missing token → 401 | `get_current_user` | `core/security.py` | 45–55 | ✅ Impl, ❌ No test | `test_security.py::TestAuthEnforcement::test_missing_auth_header_rejected` |
| **12.2** Encryption key validated at startup | `validate_encryption_key` | `core/config.py` | 63–84 | ✅ Impl, ❌ No test | `test_startup_guards.py::test_example_encryption_key_raises` |
| **12.2** Invalid Fernet key rejected | `Fernet(raw_value)` check | `core/config.py` | 78–83 | ✅ Impl, ❌ No test | `test_startup_guards.py::test_invalid_fernet_key_raises` |
| **12.2** PAT encrypted before persist | `_encrypt_pat()` | `integrations/bitbucket.py` | 389–397 | ✅ Impl, ❌ No test | `test_encryption.py::TestPatRoundTrip::test_encrypt_decrypt_round_trip` |
| **12.2** PAT decrypt restores original | `_decrypt_pat()` | `integrations/bitbucket.py` | 399–410 | ✅ Impl, ❌ No test | `test_encryption.py::TestPatRoundTrip::test_encrypt_decrypt_round_trip` |
| **12.2** GET settings masks PAT | `mask_pat()` | `integrations/bitbucket.py` | 412–422 | ✅ Impl, ❌ No test | `test_encryption.py::TestMaskPat::test_mask_shows_last_four` |
| **12.2** Wrong key → decrypt failure | `InvalidToken` exception | `integrations/bitbucket.py` | 403–408 | ✅ Impl, ❌ No test | `test_encryption.py::TestPatRoundTrip::test_wrong_key_raises` |
| **12.3** SSRF: private IP rejected | `_validate_url_not_private()` | `integrations/bitbucket.py` | 41–61 | ✅ Impl, ❌ No test | `test_security.py::TestSSRFProtection::test_private_ip_rejected` |
| **12.3** SSRF: localhost rejected | `_validate_url_not_private()` | `integrations/bitbucket.py` | 45–48 | ✅ Impl, ❌ No test | `test_security.py::TestSSRFProtection::test_localhost_rejected` |
| **12.3** SSRF: public URL allowed | `_validate_url_not_private()` | `integrations/bitbucket.py` | 41–61 | ✅ Impl, ❌ No test | `test_security.py::TestSSRFProtection::test_public_url_allowed` |
| **12.3** SSRF: allow_private_urls bypass | `get_settings().allow_private_urls` | `integrations/bitbucket.py` | 42–43 | ✅ Impl, ❌ No test | `test_security.py::TestSSRFProtection::test_allow_private_urls_bypass` |
| **12.4** Secret scrubbing detects secrets | `_scrub_secrets()` | `pipeline/pipeline.py` | 920–968 | ✅ Impl, ❌ No test | `test_security.py::TestSecretScrubbing::test_flagged_files_detected` |
| **12.4** Flagged files skipped in parsing | `if rel_path in flagged_files` | `pipeline/pipeline.py` | 1029–1031 | ✅ Impl, ❌ No test | `test_security.py::TestSecretScrubbing::test_flagged_files_excluded_from_parsing` |
| **12.4** Warnings recorded for flagged files | `AnalysisResult.flagged_files` | `pipeline/pipeline.py` | 969–975 | ✅ Impl, ❌ No test | `test_security.py::TestSecretScrubbing::test_scrubbing_warnings_recorded` |
| **12.5** Git logs redact PAT | `_sanitize_git_output()` | `integrations/bitbucket.py` | 375–378 | ✅ Impl, ❌ No test | `test_security.py::TestGitLogSanitization::test_pat_redacted_in_git_output` |
| **12.5** Shallow clone uses `--depth 1` | `["git", "clone", "--depth", "1"]` | `integrations/bitbucket.py` | 165 | ✅ Impl, ❌ No test | `test_security.py::TestDataHandling::test_shallow_clone_args` |
| **12.5** SSL verification default True | `bitbucket_verify_ssl: bool = True` | `core/config.py` | 42 | ✅ Impl, ❌ No test | `test_security.py::TestTransportSecurity::test_ssl_verification_default_true` |

---

## 3. Test Plan

### 3.1 `apps/api/tests/unit/test_startup_guards.py`

**Purpose**: Unit tests for fail-fast startup validation. These tests exercise `Settings` validators directly by constructing `Settings` with bad inputs. No database, no HTTP, no async.

**File path**: `apps/api/tests/unit/test_startup_guards.py`

#### Fixtures

None required — all tests instantiate `Settings` directly.

The conftest.py pre-sets `ARCHLENS_APP_TOKEN` and `ARCHLENS_SETTINGS_ENCRYPTION_KEY` environment variables. To test bad values, each test uses `monkeypatch` to override those env vars before constructing `Settings`.

#### Mock Strategy

- **No mocks needed** — `Settings` is a Pydantic model; instantiation triggers validators synchronously
- Use `monkeypatch.setenv` / `monkeypatch.delenv` to inject invalid values
- Use `pytest.raises(ValidationError)` to assert the model construction fails with the expected message

#### Test Functions

| Test Name | Validates |
|---|---|
| `test_missing_token_raises` | Empty `ARCHLENS_APP_TOKEN` causes `ValidationError` at startup |
| `test_placeholder_token_raises` | Literal `"replace-with-a-long-random-token"` causes `ValidationError` |
| `test_valid_token_accepted` | A non-placeholder token passes validation |
| `test_example_encryption_key_raises` | Known example key `"txIn4GHQRIhKtLXMn9cY27zaliE9Ly76qaR21MHzBNM="` causes `ValidationError` |
| `test_invalid_fernet_key_raises` | Non-base64 garbage string causes `ValidationError` with "Invalid Fernet key" |
| `test_valid_fernet_key_accepted` | A freshly generated `Fernet.generate_key()` key passes validation |
| `test_token_error_message_content` | ValidationError message contains the hint text from the validator |
| `test_encryption_key_error_suggests_command` | ValidationError message for example key contains the `Fernet.generate_key()` command hint |

---

### 3.2 `apps/api/tests/unit/test_encryption.py`

**Purpose**: Unit tests for credential encryption/decryption and PAT masking functions. These test `_encrypt_pat`, `_decrypt_pat`, and `mask_pat` directly, bypassing the HTTP layer entirely. No database, no HTTP.

**File path**: `apps/api/tests/unit/test_encryption.py`

#### Fixtures

- `fernet_key` (function-scoped): Generates a fresh `Fernet.generate_key().decode()` for each test
- `patch_settings_key(fernet_key)`: Uses `unittest.mock.patch` to override `get_settings().settings_encryption_key` with the fixture key
- `wrong_fernet_key`: A second independently generated Fernet key (different from `fernet_key`)

#### Mock Strategy

- **Patch `get_settings()`** using `unittest.mock.patch` (not `monkeypatch`) since `get_settings()` uses `@lru_cache` — the patch must replace the cached instance directly:
  ```python
  from unittest.mock import MagicMock, patch
  mock_settings = MagicMock()
  mock_settings.settings_encryption_key.get_secret_value.return_value = fernet_key
  with patch("archlens.services.bitbucket.get_settings", return_value=mock_settings):
      ...
  ```
- **No HTTP mocking** — these are pure unit tests on encryption functions

#### Test Functions

| Test Name | Class | Validates |
|---|---|---|
| `test_encrypt_decrypt_round_trip` | `TestPatRoundTrip` | `_decrypt_pat(_encrypt_pat(pat)) == pat` for a typical PAT string |
| `test_encrypt_produces_different_ciphertext` | `TestPatRoundTrip` | Two encryptions of the same PAT produce different ciphertexts (Fernet nonce) |
| `test_decrypt_rejects_wrong_key` | `TestPatRoundTrip` | Decrypting with a different Fernet key raises `SCMConfigurationError` |
| `test_decrypt_rejects_garbage_token` | `TestPatRoundTrip` | Passing a non-Fernet string to `_decrypt_pat` raises `SCMConfigurationError` |
| `test_empty_pat_raises` | `TestPatEdgeCases` | `_encrypt_pat("")` raises `SCMConfigurationError` |
| `test_whitespace_only_pat_raises` | `TestPatEdgeCases` | `_encrypt_pat("   ")` raises `SCMConfigurationError` (strip logic) |
| `test_pat_with_special_chars` | `TestPatEdgeCases` | PATs containing `/`, `+`, `=` (common in tokens) survive round-trip intact |
| `test_mask_shows_last_four` | `TestMaskPat` | `mask_pat("abcdef1234")` → `"****1234"` |
| `test_mask_short_pat_returns_stars` | `TestMaskPat` | PAT shorter than 4 chars → `"****"` |
| `test_mask_none_returns_empty` | `TestMaskPat` | `mask_pat(None)` → `""` |
| `test_mask_empty_string_returns_empty` | `TestMaskPat` | `mask_pat("")` → `""` |
| `test_mask_exactly_four_chars` | `TestMaskPat` | `mask_pat("1234")` → `"****1234"` (boundary) |

---

### 3.3 `apps/api/tests/integration/test_security.py`

**Purpose**: Integration tests that exercise security controls through the full FastAPI application using the `client` fixture. These tests make real HTTP requests to the app (no mocking of the app itself) but mock external dependencies (Bitbucket server, DNS resolution) using `respx` and `unittest.mock.patch`.

**File path**: `apps/api/tests/integration/test_security.py`

#### Fixtures

All standard fixtures from `conftest.py`:
- `client: AsyncClient` — the primary fixture for HTTP requests
- `db_session: AsyncSession` — for seeding and inspecting database state

Additionally, a module-level constant:
```python
AUTH_HEADERS = {"Authorization": "Bearer test-token-for-pytest-only-not-for-production"}
```

#### Mock Strategy

| What to mock | Tool | Why |
|---|---|---|
| Bitbucket HTTP API (`httpx` calls) | `respx.mock` | No real Bitbucket server in CI |
| `socket.getaddrinfo` | `unittest.mock.patch` | Control DNS resolution for SSRF tests |
| `_scrub_secrets()` return value | `unittest.mock.patch` | Control which files are "flagged" without needing real detect-secrets |
| `analyze_repo()` full call | `unittest.mock.patch` (selected tests) | Isolate scrubbing path from the full pipeline |
| Git subprocess | `unittest.mock.patch` (selected tests) | Test sanitize logic without real git |

#### Test Functions

| Test Name | Class | What It Verifies |
|---|---|---|
| `test_missing_auth_header_rejected` | `TestAuthEnforcement` | Any protected endpoint returns 401 when `Authorization` header is absent |
| `test_invalid_bearer_token_rejected` | `TestAuthEnforcement` | Wrong token value returns 401 |
| `test_valid_token_accepted` | `TestAuthEnforcement` | Correct token returns non-401 on a protected endpoint |
| `test_auth_uses_constant_time_comparison` | `TestAuthEnforcement` | `hmac.compare_digest` is used (import presence + behavior check) |
| `test_localhost_rejected_in_settings` | `TestSSRFProtection` | PUT /settings/bitbucket with `base_url: http://localhost/bitbucket` returns 400/422 |
| `test_private_ip_rejected_in_settings` | `TestSSRFProtection` | PUT /settings/bitbucket with `base_url: http://192.168.1.1/` returns 400/422 |
| `test_loopback_ipv6_rejected` | `TestSSRFProtection` | `base_url: http://[::1]/bitbucket` returns 400/422 |
| `test_public_url_passes_ssrf_check` | `TestSSRFProtection` | `base_url: https://bitbucket.example.com` passes SSRF check |
| `test_ssrf_bypass_with_allow_private_urls` | `TestSSRFProtection` | With `allow_private_urls=True` setting, private IP is accepted |
| `test_flagged_files_excluded_from_analysis` | `TestSecretScrubbing` | `AnalysisResult.flagged_files` lists files that `_scrub_secrets` returns |
| `test_scrubbing_adds_warning_to_result` | `TestSecretScrubbing` | `AnalysisResult.warnings` contains scrubbing warning when files are flagged |
| `test_clean_repo_has_no_flagged_files` | `TestSecretScrubbing` | Repo with no secret patterns produces empty `flagged_files` list |
| `test_pat_redacted_in_sanitized_output` | `TestGitLogSanitization` | `_sanitize_git_output` replaces PAT with `***` in raw git stderr |
| `test_url_credential_redacted_in_sanitized_output` | `TestGitLogSanitization` | Credentials embedded as `://user:pass@host` in clone URL are scrubbed |
| `test_ssl_verification_default_true` | `TestTransportSecurity` | `Settings().bitbucket_verify_ssl` defaults to `True` without env override |
| `test_shallow_clone_command_args` | `TestDataHandling` | `BitbucketDCConnector.clone_repo()` subprocess command contains `--depth 1 --single-branch` |
| `test_get_settings_masks_pat_in_response` | `TestCredentialMasking` | `GET /api/v1/settings/bitbucket` response contains `pat_masked` with `****` prefix and only last 4 chars visible |

---

## 4. Test Implementation Details

### 4.1 `test_startup_guards.py` — Implementation Details

#### Setup Pattern

```python
import os
import pytest
from pydantic import ValidationError
# Must clear lru_cache before each test since Settings is cached
from archlens.core.config import get_settings

@pytest.fixture(autouse=True)
def clear_settings_cache():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
```

**Critical**: `get_settings()` uses `@lru_cache(maxsize=1)`. The cache **must** be cleared before and after each test, otherwise the first instantiation bleeds into subsequent tests. Use `autouse=True` on the cache-clearing fixture.

#### `test_missing_token_raises`

```python
def test_missing_token_raises(monkeypatch):
    monkeypatch.setenv("ARCHLENS_APP_TOKEN", "")
    with pytest.raises(ValidationError) as exc_info:
        Settings()
    assert "must not be empty" in str(exc_info.value).lower() or "app_token" in str(exc_info.value).lower()
```

**Edge cases**: `"  "` (whitespace-only) should also be caught since the validator calls `.strip()`.

#### `test_placeholder_token_raises`

```python
def test_placeholder_token_raises(monkeypatch):
    monkeypatch.setenv("ARCHLENS_APP_TOKEN", "replace-with-a-long-random-token")
    with pytest.raises(ValidationError) as exc_info:
        Settings()
    assert "replaced" in str(exc_info.value).lower()
```

**Key assertion**: The error must specifically mention the token must be replaced (not just any validation error).

#### `test_example_encryption_key_raises`

```python
KNOWN_EXAMPLE_KEY = "txIn4GHQRIhKtLXMn9cY27zaliE9Ly76qaR21MHzBNM="

def test_example_encryption_key_raises(monkeypatch):
    monkeypatch.setenv("ARCHLENS_SETTINGS_ENCRYPTION_KEY", KNOWN_EXAMPLE_KEY)
    with pytest.raises(ValidationError) as exc_info:
        Settings()
    error_text = str(exc_info.value).lower()
    assert "default" in error_text or "generate" in error_text
```

**Key assertion**: Error message should contain the `Fernet.generate_key()` command hint to guide the operator.

#### `test_invalid_fernet_key_raises`

```python
def test_invalid_fernet_key_raises(monkeypatch):
    monkeypatch.setenv("ARCHLENS_SETTINGS_ENCRYPTION_KEY", "not-a-valid-fernet-key")
    with pytest.raises(ValidationError) as exc_info:
        Settings()
    assert "invalid fernet key" in str(exc_info.value).lower()
```

#### `test_valid_fernet_key_accepted`

```python
def test_valid_fernet_key_accepted(monkeypatch):
    from cryptography.fernet import Fernet
    fresh_key = Fernet.generate_key().decode()
    monkeypatch.setenv("ARCHLENS_SETTINGS_ENCRYPTION_KEY", fresh_key)
    settings = Settings()  # Must not raise
    assert settings.settings_encryption_key.get_secret_value() == fresh_key
```

---

### 4.2 `test_encryption.py` — Implementation Details

#### Setup Pattern

```python
from cryptography.fernet import Fernet
from unittest.mock import MagicMock, patch
from archlens.services.bitbucket import _encrypt_pat, _decrypt_pat, mask_pat
from archlens.services.scm import SCMConfigurationError

@pytest.fixture
def fernet_key() -> str:
    return Fernet.generate_key().decode()

@pytest.fixture
def wrong_fernet_key() -> str:
    return Fernet.generate_key().decode()

def make_mock_settings(key: str) -> MagicMock:
    """Helper to create a settings mock with a specific encryption key."""
    mock = MagicMock()
    mock.settings_encryption_key.get_secret_value.return_value = key
    return mock
```

#### `test_encrypt_decrypt_round_trip`

```python
def test_encrypt_decrypt_round_trip(fernet_key: str):
    pat = "my-secret-personal-access-token-abc123"
    with patch("archlens.services.bitbucket.get_settings", return_value=make_mock_settings(fernet_key)):
        encrypted = _encrypt_pat(pat)
        decrypted = _decrypt_pat(encrypted)
    assert decrypted == pat
    assert encrypted != pat  # Ciphertext is not plaintext
```

**Critical**: Both `_encrypt_pat` and `_decrypt_pat` must use the **same** patched settings in the **same** `with` block. If patched separately, different mock objects may be returned.

#### `test_encrypt_produces_different_ciphertext`

```python
def test_encrypt_produces_different_ciphertext(fernet_key: str):
    pat = "same-pat-value"
    with patch("archlens.services.bitbucket.get_settings", return_value=make_mock_settings(fernet_key)):
        ciphertext1 = _encrypt_pat(pat)
        ciphertext2 = _encrypt_pat(pat)
    # Fernet uses random IV per encryption — same input produces different output
    assert ciphertext1 != ciphertext2
```

#### `test_decrypt_rejects_wrong_key`

```python
def test_decrypt_rejects_wrong_key(fernet_key: str, wrong_fernet_key: str):
    pat = "super-secret-token"
    with patch("archlens.services.bitbucket.get_settings", return_value=make_mock_settings(fernet_key)):
        encrypted = _encrypt_pat(pat)

    # Attempt decrypt with a different key
    with patch("archlens.services.bitbucket.get_settings", return_value=make_mock_settings(wrong_fernet_key)):
        with pytest.raises(SCMConfigurationError, match="could not be decrypted"):
            _decrypt_pat(encrypted)
```

**Edge case**: The error class must be `SCMConfigurationError` (from `archlens.services.scm`), not `cryptography.fernet.InvalidToken` — the function wraps the low-level exception.

#### `test_mask_shows_last_four`

```python
@pytest.mark.parametrize("pat,expected", [
    ("abcdef1234", "****1234"),
    ("1234",       "****1234"),
    ("abc",        "****"),
    ("",           ""),
    (None,         ""),
    ("  ",         ""),  # whitespace-only stripped to empty
])
def test_mask_pat_parametrized(pat, expected):
    assert mask_pat(pat) == expected
```

**Use `parametrize`** to cover all edge cases in a single test function instead of 5 separate functions.

---

### 4.3 `test_security.py` — Implementation Details

#### Module-Level Setup

```python
"""Integration tests for Phase 4 Stream B: Security Controls Validation.

Tests every §12 control through the running FastAPI app.
"""
from __future__ import annotations

import ipaddress
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import respx
from httpx import AsyncClient

AUTH_HEADERS = {"Authorization": "Bearer test-token-for-pytest-only-not-for-production"}
SETTINGS_ENDPOINT = "/api/v1/settings/bitbucket"
HEALTH_ENDPOINT = "/health/live"
```

#### `TestAuthEnforcement` — Key Patterns

```python
@pytest.mark.asyncio
class TestAuthEnforcement:
    async def test_missing_auth_header_rejected(self, client: AsyncClient):
        resp = await client.get(SETTINGS_ENDPOINT)
        assert resp.status_code == 401
        assert "missing" in resp.json()["detail"].lower()

    async def test_invalid_bearer_token_rejected(self, client: AsyncClient):
        resp = await client.get(
            SETTINGS_ENDPOINT,
            headers={"Authorization": "Bearer definitely-wrong-token"}
        )
        assert resp.status_code == 401

    async def test_valid_token_accepted(self, client: AsyncClient):
        resp = await client.get(SETTINGS_ENDPOINT, headers=AUTH_HEADERS)
        # 200 (settings exist) or 404 (no settings seeded) — either is OK, not 401
        assert resp.status_code != 401
```

**Note**: Don't test `hmac.compare_digest` by measuring timing — that's not practical. Instead, verify the import and use in a code inspection test:

```python
    def test_constant_time_comparison_is_used(self):
        """Verify security.py imports and calls hmac.compare_digest."""
        import archlens.core.security as security_module
        import inspect
        source = inspect.getsource(security_module)
        assert "hmac.compare_digest" in source
```

#### `TestSSRFProtection` — Key Patterns

The SSRF check happens inside `BitbucketDCConnector.__init__()` which is called by the settings service when validating a new Bitbucket URL. The API validates URLs via the service layer, so the HTTP endpoint is the correct integration point.

```python
@pytest.mark.asyncio
class TestSSRFProtection:
    async def test_localhost_rejected_in_settings(self, client: AsyncClient):
        payload = {
            "base_url": "http://localhost/bitbucket",
            "username": "testuser",
            "pat": "sometoken",
            "verify_ssl": True,
        }
        resp = await client.put(SETTINGS_ENDPOINT, json=payload, headers=AUTH_HEADERS)
        # Either 400 (validation error from service) or 422 (Pydantic HttpUrl rejects localhost)
        assert resp.status_code in (400, 422)

    async def test_private_ip_rejected_in_settings(self, client: AsyncClient):
        # Patch getaddrinfo to return a private IP for the hostname
        with patch("archlens.services.bitbucket.socket.getaddrinfo") as mock_dns:
            mock_dns.return_value = [(None, None, None, None, ("192.168.1.100", 0))]
            payload = {
                "base_url": "https://internal-bitbucket.corp.example/",
                "username": "testuser",
                "pat": "sometoken",
                "verify_ssl": True,
            }
            resp = await client.put(SETTINGS_ENDPOINT, json=payload, headers=AUTH_HEADERS)
        assert resp.status_code in (400, 422)

    async def test_public_url_passes_ssrf_check(self, client: AsyncClient):
        # Patch DNS to return a real public IP
        with patch("archlens.services.bitbucket.socket.getaddrinfo") as mock_dns:
            mock_dns.return_value = [(None, None, None, None, ("93.184.216.34", 0))]
            # Also need to mock httpx to prevent real connection attempt
            with respx.mock:
                respx.get("https://bitbucket.example.com/rest/api/1.0/application-properties").mock(
                    return_value=httpx.Response(200, json={"version": "8.0"})
                )
                payload = {
                    "base_url": "https://bitbucket.example.com",
                    "username": "testuser",
                    "pat": "sometoken",
                    "verify_ssl": False,
                }
                resp = await client.put(SETTINGS_ENDPOINT, json=payload, headers=AUTH_HEADERS)
        # Should not be rejected for SSRF (may fail for other reasons like auth test)
        assert resp.status_code not in (400,)  # 400 would indicate SSRF rejection
```

#### `TestSecretScrubbing` — Golden Fixture Strategy

Create a **minimal golden fixture directory** for the scrubbing test at `apps/api/tests/fixtures/secret_scrubbing/`. This is a real directory with real files that `_scrub_secrets()` will scan.

The golden fixture needs:
- A file containing a pattern that detect-secrets will flag (e.g., a fake API key pattern)
- A "clean" file with no secret patterns

```python
from pathlib import Path
import tempfile
import shutil

FIXTURES_DIR = Path(__file__).parent.parent / "fixtures" / "secret_scrubbing"

class TestSecretScrubbing:
    def test_flagged_files_detected(self, tmp_path: pytest.TempPathFactory):
        """_scrub_secrets() returns files containing secret patterns."""
        # Create a temp repo structure with a flagged config file
        repo = tmp_path / "myrepo"
        config_dir = repo / "src" / "main" / "resources"
        config_dir.mkdir(parents=True)
        config_file = config_dir / "application.yml"
        config_file.write_text(
            "server:\n  port: 8080\n"
            "spring:\n  datasource:\n"
            "    password: AKIAIOSFODNN7EXAMPLE\n"  # fake AWS key pattern
        )

        from archlens.services.analysis.pipeline import _scrub_secrets
        flagged = _scrub_secrets(repo)

        assert len(flagged) > 0
        assert any("application.yml" in f for f in flagged)
```

**Alternative approach** (if detect-secrets behavior is fragile in CI): Mock `_scrub_secrets` itself and test its integration with `_parse_config_files`:

```python
    def test_flagged_files_excluded_from_parsing(self, tmp_path):
        """Files returned by _scrub_secrets are not parsed for config."""
        repo = tmp_path / "repo"
        config_dir = repo / "src" / "main" / "resources"
        config_dir.mkdir(parents=True)
        flagged_file = config_dir / "application.yml"
        flagged_file.write_text("spring.datasource.url: jdbc:postgresql://...")

        from archlens.services.analysis.pipeline import _parse_config_files
        from archlens.services.analysis.pipeline import ModuleInfo

        module = ModuleInfo(
            name="myservice",
            path=repo,
            build_tool="maven",
            canonical_service_name=None,
        )

        # Pass the file as already-flagged — it should be skipped
        flagged_paths = [str(flagged_file.relative_to(repo))]
        result = _parse_config_files(repo, flagged_paths, [module])
        # The raw_config for this module should be empty (file was skipped)
        assert result == {} or all(not v for v in result.values())
```

#### `TestGitLogSanitization` — Key Pattern

Test `_sanitize_git_output` directly (it's a method on `BitbucketDCConnector`):

```python
class TestGitLogSanitization:
    def test_pat_redacted_in_git_output(self):
        from archlens.services.bitbucket import BitbucketDCConnector
        from unittest.mock import patch

        with patch("archlens.services.bitbucket.socket.getaddrinfo") as mock_dns, \
             patch("archlens.services.bitbucket.get_settings") as mock_settings:
            mock_dns.return_value = [(None, None, None, None, ("93.184.216.34", 0))]
            mock_settings.return_value.allow_private_urls = False
            mock_settings.return_value.allow_private_urls = False

            connector = BitbucketDCConnector(
                base_url="https://bitbucket.example.com",
                username="user",
                pat="my-secret-pat-value",
                verify_ssl=False,
            )

        raw_output = "error: cloning https://user:my-secret-pat-value@bitbucket.example.com failed"
        sanitized = connector._sanitize_git_output(raw_output)

        assert "my-secret-pat-value" not in sanitized
        assert "***" in sanitized

    def test_url_credential_pattern_redacted(self):
        """Pattern ://user:pass@ is replaced generically."""
        # ... similar setup ...
        raw_output = "fatal: repository 'https://jdoe:ghp_secrettoken123@github.com/repo' not found"
        sanitized = connector._sanitize_git_output(raw_output)
        assert "ghp_secrettoken123" not in sanitized
```

#### `TestTransportSecurity` — Key Pattern

```python
class TestTransportSecurity:
    def test_ssl_verification_default_true(self):
        """SSL verification is True when env var is not set."""
        from archlens.core.config import Settings
        from cryptography.fernet import Fernet
        # Build Settings with minimal valid config; no SSL env var
        settings = Settings(
            db_url="postgresql+asyncpg://x:x@localhost/x",
            migration_db_url="postgresql://x:x@localhost/x",
            app_token="test-token-for-pytest-only-not-for-production",
            settings_encryption_key=Fernet.generate_key().decode(),
        )
        assert settings.bitbucket_verify_ssl is True

    def test_ssl_verification_can_be_disabled(self, monkeypatch):
        """SSL verification can be disabled via env var (for dev environments)."""
        from archlens.core.config import get_settings
        get_settings.cache_clear()
        monkeypatch.setenv("ARCHLENS_BITBUCKET_VERIFY_SSL", "false")
        settings = Settings(...)
        assert settings.bitbucket_verify_ssl is False
```

#### `TestCredentialMasking` — Key Pattern

```python
@pytest.mark.asyncio
class TestCredentialMasking:
    async def test_get_settings_masks_pat_in_response(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """GET /settings/bitbucket returns pat_masked, never the raw PAT."""
        from archlens.db.models import AppSetting
        from archlens.services.bitbucket import BITBUCKET_CONFIG_KEY, _encrypt_pat

        # Seed database with an encrypted PAT
        raw_pat = "test-pat-abcdef1234"
        encrypted_pat = _encrypt_pat(raw_pat)
        setting = AppSetting(
            key=BITBUCKET_CONFIG_KEY,
            value={
                "base_url": "https://bitbucket.example.com",
                "username": "testuser",
                "pat": encrypted_pat,
                "verify_ssl": True,
            },
            is_encrypted=True,
        )
        db_session.add(setting)
        await db_session.commit()

        resp = await client.get(SETTINGS_ENDPOINT, headers=AUTH_HEADERS)
        assert resp.status_code == 200

        data = resp.json()
        assert "pat_masked" in data
        assert raw_pat not in str(data)  # Raw PAT never appears in response
        assert data["pat_masked"].startswith("****")
        assert data["pat_masked"].endswith(raw_pat[-4:])  # Last 4 chars visible
```

---

## 5. File Inventory

| File | Action | Risk | Justification |
|---|---|---|---|
| `apps/api/tests/unit/test_startup_guards.py` | **Create** | 🟢 Low | New test file; no source code changes |
| `apps/api/tests/unit/test_encryption.py` | **Create** | 🟢 Low | New test file; no source code changes |
| `apps/api/tests/integration/test_security.py` | **Create** | 🟢 Low | New test file in empty directory |
| `apps/api/tests/fixtures/secret_scrubbing/` | **Create** | 🟢 Low | Test fixture files for scrubbing golden test |

No source files are modified. No CI configuration is changed. This stream is purely additive.

---

## 6. Verification Checklist

After implementing all tests, verify each control is proven:

### §12.1 Authentication

- [ ] `pytest tests/unit/test_startup_guards.py::test_missing_token_raises` → **PASS**
- [ ] `pytest tests/unit/test_startup_guards.py::test_placeholder_token_raises` → **PASS**
- [ ] `pytest tests/unit/test_startup_guards.py::test_valid_token_accepted` → **PASS**
- [ ] `pytest tests/integration/test_security.py::TestAuthEnforcement::test_missing_auth_header_rejected` → **PASS**
- [ ] `pytest tests/integration/test_security.py::TestAuthEnforcement::test_invalid_bearer_token_rejected` → **PASS**
- [ ] `pytest tests/integration/test_security.py::TestAuthEnforcement::test_valid_token_accepted` → **PASS**
- [ ] `pytest tests/integration/test_security.py::TestAuthEnforcement::test_constant_time_comparison_is_used` → **PASS**

### §12.2 Credential Encryption

- [ ] `pytest tests/unit/test_startup_guards.py::test_example_encryption_key_raises` → **PASS**
- [ ] `pytest tests/unit/test_startup_guards.py::test_invalid_fernet_key_raises` → **PASS**
- [ ] `pytest tests/unit/test_startup_guards.py::test_valid_fernet_key_accepted` → **PASS**
- [ ] `pytest tests/unit/test_encryption.py::TestPatRoundTrip::test_encrypt_decrypt_round_trip` → **PASS**
- [ ] `pytest tests/unit/test_encryption.py::TestPatRoundTrip::test_decrypt_rejects_wrong_key` → **PASS**
- [ ] `pytest tests/unit/test_encryption.py::TestMaskPat` → **PASS** (all parametrized cases)
- [ ] `pytest tests/integration/test_security.py::TestCredentialMasking::test_get_settings_masks_pat_in_response` → **PASS**

### §12.3 SSRF Protection

- [ ] `pytest tests/integration/test_security.py::TestSSRFProtection::test_localhost_rejected_in_settings` → **PASS**
- [ ] `pytest tests/integration/test_security.py::TestSSRFProtection::test_private_ip_rejected_in_settings` → **PASS**
- [ ] `pytest tests/integration/test_security.py::TestSSRFProtection::test_loopback_ipv6_rejected` → **PASS**
- [ ] `pytest tests/integration/test_security.py::TestSSRFProtection::test_public_url_passes_ssrf_check` → **PASS**

### §12.4 Secret Scrubbing

- [ ] `pytest tests/integration/test_security.py::TestSecretScrubbing::test_flagged_files_detected` → **PASS**
- [ ] `pytest tests/integration/test_security.py::TestSecretScrubbing::test_flagged_files_excluded_from_parsing` → **PASS**
- [ ] `pytest tests/integration/test_security.py::TestSecretScrubbing::test_clean_repo_has_no_flagged_files` → **PASS**

### §12.5 Data Handling

- [ ] `pytest tests/integration/test_security.py::TestGitLogSanitization::test_pat_redacted_in_git_output` → **PASS**
- [ ] `pytest tests/integration/test_security.py::TestGitLogSanitization::test_url_credential_pattern_redacted` → **PASS**
- [ ] `pytest tests/integration/test_security.py::TestDataHandling::test_shallow_clone_command_args` → **PASS**

### §12.6 Transport Security

- [ ] `pytest tests/integration/test_security.py::TestTransportSecurity::test_ssl_verification_default_true` → **PASS**

### Full Suite Run

- [ ] `pnpm api:test` from repo root → all new tests pass, no existing tests broken
- [ ] `pnpm api:lint` → no new lint errors
- [ ] `mypy src/` in `apps/api/` → no new type errors (test files don't require strict mypy)

---

## 7. Gotchas & Warnings

### 7.1 `get_settings()` LRU Cache — Most Likely Failure Point

`get_settings()` is decorated with `@lru_cache(maxsize=1)`. If the cache is **not cleared** between tests that modify env vars, a test that runs after a successful test will read stale settings from the cache.

**Fix**: Add `autouse=True` fixture in every test module that touches Settings:

```python
@pytest.fixture(autouse=True)
def clear_settings_cache():
    from archlens.core.config import get_settings
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
```

Do **not** use `monkeypatch` to clear this — `monkeypatch` restores env vars but does not clear the cache.

### 7.2 SSRF Test — Pydantic HttpUrl Validation Intercepts First

`BitbucketConfigCreate` uses `base_url: HttpUrl`, which is a Pydantic type that does its own validation. `http://localhost/bitbucket` may be rejected at the Pydantic schema level (422) before the service-layer SSRF check fires (400).

**Implication**: Tests that assert `resp.status_code in (400, 422)` are correct. Tests that assert only `400` will fail for localhost/loopback because Pydantic rejects the URL at the model level.

### 7.3 detect-secrets Behavior Is Non-Deterministic Across Plugin Versions

The set of patterns that detect-secrets flags can change between versions. Fake AWS key patterns (`AKIAIOSFODNN7EXAMPLE`) are stable across versions, but:
- Some plugins must be explicitly enabled
- The test must use the same detect-secrets version pinned in `pyproject.toml`

**Fallback strategy**: If `test_flagged_files_detected` is flaky in CI, mock `_scrub_secrets()` to return a known list and test the *integration* between scrubbing output and `_parse_config_files` separately.

### 7.4 `socket.getaddrinfo` Patching Scope

The SSRF check calls `socket.getaddrinfo` imported in the `bitbucket` module's namespace. The correct patch path is:

```python
patch("archlens.services.bitbucket.socket.getaddrinfo")
```

Not `patch("socket.getaddrinfo")` — that patches the global socket module and may affect other code running in the same test.

### 7.5 Database Fixture vs. App Fixture Lifecycle

The `client` fixture uses `ASGITransport`, which runs the app in-process. The `db_session` fixture creates a separate session that rolls back after each test. When you seed data in `db_session` and then call the app via `client`, the app creates its **own** database sessions — it does not use the test's `db_session` transaction.

**Implication**: Data seeded via `db_session` that is committed (via `await db_session.commit()`) **will be visible** to the app. Data added but not committed will **not** be visible. For the credential masking test, always `await db_session.commit()` after seeding.

**Cleanup**: The `db_session` fixture rolls back after the test, so committed data from test seeds is cleaned up automatically by the transaction rollback at test teardown.

### 7.6 `respx.mock` Must Be Used As Context Manager (Not Decorator)

In async test classes, `respx.mock` works correctly as a context manager inside the test body:

```python
async def test_example(self, client):
    with respx.mock:
        respx.get("https://...").mock(return_value=httpx.Response(200))
        resp = await client.get(...)
```

Do **not** use `@respx.mock` as a class-level decorator on async test classes — it may not correctly wrap async methods.

### 7.7 `BitbucketDCConnector` Constructor Calls SSRF Check

Instantiating `BitbucketDCConnector` directly in tests (for `TestGitLogSanitization`) will trigger `_validate_url_not_private()` during `__init__`. You must mock the DNS resolution before constructing the connector, even in unit tests that only want to test `_sanitize_git_output`.

### 7.8 Empty `_scrub_secrets` Return on Import Failure

`_scrub_secrets()` wraps the `detect_secrets` import in a `try/except` that returns `[]` on any failure. If `detect-secrets` is not installed in the test environment, the function silently returns an empty list. Always verify `detect-secrets` is in the installed packages before running scrubbing tests:

```python
def test_detect_secrets_importable():
    """Verify detect-secrets is installed and importable."""
    from detect_secrets import SecretsCollection
    assert SecretsCollection is not None
```

### 7.9 `ModuleInfo` Dataclass May Require Additional Fields

The `_parse_config_files` test uses `ModuleInfo` directly. Check the actual `ModuleInfo` dataclass definition in `pipeline.py` for all required fields before constructing test instances — it may have more required fields than shown in the exploration output.

### 7.10 `curated_by` Identity Is Not Tested Here

The §12.1 control that `curated_by` is derived from the auth token and never from the request body is not explicitly tested by Stream B. This is covered implicitly by the curation API tests (Stream C territory). Stream B only tests the authentication layer itself.

---

## 8. Implementation Order

Within Stream B, implement in this order to maximize feedback speed:

1. **`test_startup_guards.py`** — Fastest to implement and run; no HTTP, no DB. Proves you understand the caching issue before touching integration tests.
2. **`test_encryption.py`** — Pure unit tests; validates understanding of `_encrypt_pat`/`_decrypt_pat` signatures and error types.
3. **`test_security.py` — Auth and transport sections** — Simple HTTP assertions; minimal mocking needed.
4. **`test_security.py` — SSRF section** — Requires DNS mocking; validate mock scope before running.
5. **`test_security.py` — Credential masking** — Requires DB seeding; validates the full save→retrieve→mask path.
6. **`test_security.py` — Secret scrubbing** — Most complex; use the fallback mock approach if detect-secrets behavior is unstable.

Run `pnpm api:test -- tests/unit/test_startup_guards.py -v` after step 1, `pnpm api:test -- tests/unit/ -v` after step 2, and `pnpm api:test -- tests/ -v` for the full suite at the end.
