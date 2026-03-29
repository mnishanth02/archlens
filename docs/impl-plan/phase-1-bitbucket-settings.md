# Phase 1 — Stream A: Bitbucket Connector & Settings

> **Phase**: 1 (Backend Core)
> **Stream**: A — Bitbucket connector + settings endpoints
> **Model used for planning**: GPT-5.4
> **Source of truth**: `docs/development-plan.md` §7.2, §8.2, §8.3

---

## 0. Scope

This stream delivers the full Bitbucket Data Center integration surface required before scan
orchestration can target real repositories:

1. **Settings CRUD** for storing and updating the Bitbucket connection profile in `app_settings`.
2. **Connection test** that validates credentials and connectivity without persisting transient
   request data.
3. **Project/repository catalog endpoints** so the frontend can browse visible Bitbucket projects
   and repositories during setup.
4. **SCM abstraction layer** so later scan services depend on a stable connector contract rather
   than Bitbucket-specific code.
5. **Credential encryption** for PAT-at-rest storage using the existing
   `ARCHLENS_SETTINGS_ENCRYPTION_KEY` / `Settings.settings_encryption_key`.
6. **Environment bootstrap** so first startup can seed the database from deployment-provided env
   vars without requiring a manual settings save.

This stream does **not** implement scan orchestration, webhook ingestion, background scheduling
execution, or repository analysis. It establishes the connector and configuration substrate that
Stream B and later streams consume.

---

## 1. Pre-requisites

Before any code in this stream is implemented or enabled, the canonical Phase 1 enum migration
must be applied first.

- Reference the overview document named in the source-of-truth plan for the canonical ordering of
  Phase 1 work.
- In this repository, Stream B already documents the required enum migration for `scan_jobs` and
  `scan_repo_status`; that migration must land before broader Phase 1 runtime wiring is considered
  complete.
- The Bitbucket/settings stream does not itself require a new schema migration, but it assumes the
  project is operating from the canonical Phase 1 baseline rather than the initial Phase 0 enum
  set.

Implementation note: do **not** couple settings endpoints to migration execution logic. The app
should simply assume migrations are run before deployment, while documenting this dependency here.

---

## 2. File Inventory

```text
apps/api/src/archlens/
├── services/
│   ├── scm.py                 ← NEW
│   └── bitbucket.py           ← NEW
├── api/routes/
│   ├── settings.py            ← NEW
│   └── bitbucket.py           ← NEW
├── schemas/
│   └── settings.py            ← NEW
└── main.py                    ← MODIFIED
```

### New files

1. `services/scm.py` — abstract SCM contract, DTOs, and exception hierarchy.
2. `services/bitbucket.py` — Bitbucket Data Center connector, settings persistence helpers,
   encryption helpers, bootstrap flow, and catalog adapters.
3. `api/routes/settings.py` — authenticated CRUD and connection-test endpoints for persisted
   settings.
4. `api/routes/bitbucket.py` — authenticated catalog-browsing endpoints backed by an ephemeral
   Bitbucket connector.
5. `schemas/settings.py` — all request/response schemas and validators for settings plus catalog
   responses.

### Modified files

1. `main.py` — include the new routers and call Bitbucket env bootstrap during lifespan startup.

---

## 3. SCM Abstraction Layer (`services/scm.py`)

`services/scm.py` is the contract boundary between orchestration code and any concrete source-code
management provider.

### 3.1 Goals

1. Allow scan services to code against a provider-neutral interface.
2. Keep Bitbucket-specific pagination, auth, and URL details out of route handlers and later scan
   services.
3. Provide a narrow abstraction sized for current Phase 1 needs, without prematurely modeling every
   SCM feature.

### 3.2 Required abstract base class

Define an `SCMConnector` `ABC` with these four abstract async methods:

```python
class SCMConnector(ABC):
    @abstractmethod
    async def authenticate(self) -> None: ...

    @abstractmethod
    async def list_projects(self, *, page: int, page_size: int) -> tuple[list[Project], int]: ...

    @abstractmethod
    async def list_repos(
        self,
        *,
        project_key: str,
        page: int,
        page_size: int,
    ) -> tuple[list[Repo], int]: ...

    @abstractmethod
    async def clone_repo(
        self,
        *,
        project_key: str,
        repo_slug: str,
        destination: Path,
        branch: str | None = None,
    ) -> None: ...
```

Return shape guidance:

- `list_projects()` returns `(items, total)`
- `list_repos()` returns `(items, total)`
- Routes can map those tuples into `{items, page, page_size, total}` response models.

### 3.3 DTOs

Define immutable transport objects with `dataclass(slots=True, frozen=True)`:

```python
@dataclass(slots=True, frozen=True)
class Project:
    id: str
    key: str
    name: str
    description: str | None = None


@dataclass(slots=True, frozen=True)
class Repo:
    id: str
    project_key: str
    slug: str
    name: str
    description: str | None = None
    default_branch: str | None = None
    clone_url: str | None = None
```

The DTOs should intentionally contain only fields the API/UI needs in Phase 1. Any provider-native
payloads should remain internal to the connector implementation.

### 3.4 Exception hierarchy

Create a connector-specific exception tree:

```python
class SCMError(Exception): ...


class SCMConfigurationError(SCMError): ...
class SCMAuthenticationError(SCMError): ...
class SCMNetworkError(SCMError): ...
class SCMSslError(SCMError): ...
class SCMNotFoundError(SCMError): ...
class SCMCloneError(SCMError): ...
```

Usage rules:

- `SCMConfigurationError` for missing/invalid local configuration before any upstream call.
- `SCMAuthenticationError` for 401/403 or otherwise explicit auth rejection.
- `SCMNetworkError` for DNS, connect, timeout, protocol, and other transport errors.
- `SCMSslError` for certificate verification/TLS failures when `verify_ssl=True`.
- `SCMNotFoundError` for unknown project/repository cases.
- `SCMCloneError` for non-zero git subprocess exits.

This hierarchy is the basis for HTTP error mapping in settings and catalog routes.

---

## 4. Bitbucket DC Connector (`services/bitbucket.py`)

`services/bitbucket.py` provides the concrete `BitbucketDCConnector(SCMConnector)` implementation.

### 4.1 Constructor contract

The connector should accept the minimal configuration needed to execute calls:

```python
BitbucketDCConnector(
    *,
    base_url: str,
    username: str,
    pat: str,
    verify_ssl: bool = True,
    timeout: float = 15.0,
)
```

Implementation expectations:

- Normalize `base_url` once at construction time (strip trailing slash).
- Reject blank `base_url`, `username`, or `pat` with `SCMConfigurationError`.
- Keep the raw PAT only in memory for the lifetime of the connector instance.

### 4.2 HTTP client behavior

Use `httpx.AsyncClient` with:

- `base_url=<normalized base_url>`
- `verify=<verify_ssl>`
- a reasonable default timeout (`httpx.Timeout(...)`; total around 15s is adequate)
- headers:
  - `Authorization: Bearer {PAT}`
  - `Accept: application/json`

The connector should either:

1. create/close an internal client via `async with`, or
2. implement async context manager methods if a longer-lived client is desired.

For this stream, short-lived per-request clients are acceptable because the expected traffic volume
is low and route handlers remain simple.

### 4.3 Bitbucket REST endpoints

Support these upstream endpoints exactly:

1. `GET /rest/api/1.0/application-properties`
   - used for connection testing/authentication verification
   - extract `version` or equivalent server-version field for response reporting
2. `GET /rest/api/1.0/projects?start={start}&limit={limit}`
   - list visible projects
3. `GET /rest/api/1.0/projects/{key}/repos?start={start}&limit={limit}`
   - list visible repositories for a project
4. `GET /rest/api/1.0/projects/{key}/repos/{slug}/default-branch`
   - fallback when repo payload does not directly expose default branch

### 4.4 Pagination translation

Bitbucket DC pagination is not page-number based. It returns:

- `start`
- `limit`
- `isLastPage`
- `nextPageStart`
- `size` / `values`

ArchLens API responses must expose:

- `page`
- `page_size`
- `total`

Translation strategy:

1. Incoming API page params are 1-based.
2. Compute Bitbucket `start = (page - 1) * page_size`.
3. Pass `limit = page_size`.
4. Compute `total` defensively:
   - if Bitbucket exposes an explicit total, use it
   - otherwise infer a lower-bound total from `start + len(values)` and bump to
     `nextPageStart` when `isLastPage` is `False`
5. Return `total` sufficient for stable frontend pagination even if Bitbucket only provides
   partial pagination metadata.

Because Bitbucket Server/DC APIs often omit a true grand total, the implementation should document
that `total` may be an inferred estimate until the last page is reached. The API contract remains
stable, while the UI can still paginate reliably.

### 4.5 Project mapping

Map each Bitbucket project item into `Project`:

- `id` ← upstream integer `id`, converted to `str`
- `key` ← upstream `key`
- `name` ← upstream `name`
- `description` ← upstream `description` if present

Project keys should be normalized to uppercase at API/schema boundaries, but the connector should
preserve the upstream value if it is already canonical.

### 4.6 Repository mapping

Map each repository item into `Repo`:

- `id` ← upstream integer `id`, converted to `str`
- `project_key`
- `slug`
- `name`
- `description`
- `default_branch`
- `clone_url`

Preferred source for `clone_url`:

1. inspect Bitbucket clone links and prefer HTTP(S) clone URLs
2. if absent, allow `clone_url=None` and let cloning build a fallback URL if needed

Preferred source for `default_branch`:

1. use repo payload data if present
2. otherwise call the `default-branch` endpoint lazily for the specific repo

### 4.7 Clone behavior

Repository cloning for downstream scan services should use:

```python
await asyncio.create_subprocess_exec(
    "git",
    "clone",
    "--depth",
    "1",
    "--single-branch",
    ...,
)
```

Rules:

1. Clone only one branch when `branch` is supplied.
2. If no branch is supplied, prefer the repo default branch if known.
3. Inject auth into the clone operation safely:
   - prefer a temporary authenticated URL built from PAT or an HTTP header strategy supported by
     git invocation
   - do not log secrets
4. Capture `stdout`/`stderr`.
5. On non-zero exit, raise `SCMCloneError` with a sanitized message.

Since this stream is planning-only, the implementation document should state that command assembly
must be isolated in a helper so it can be unit tested without spawning git.

### 4.8 Error translation

Map upstream failures into the SCM exception tree:

- 401 / 403 → `SCMAuthenticationError`
- 404 on project/repo resources → `SCMNotFoundError`
- TLS verification exceptions → `SCMSslError`
- `httpx.TimeoutException`, `httpx.ConnectError`, network transport failures → `SCMNetworkError`
- malformed local config → `SCMConfigurationError`

Avoid leaking raw upstream bodies directly to API consumers; log diagnostic detail internally,
return stable application error codes externally.

---

## 5. Credential Encryption (`services/bitbucket.py` helpers)

PAT persistence must use Fernet encryption backed by the existing runtime config key.

### 5.1 Helper functions

Implement:

```python
def get_fernet() -> Fernet: ...
def encrypt_pat(raw_pat: str) -> str: ...
def decrypt_pat(encrypted_pat: str) -> str: ...
```

Expected behavior:

1. `get_fernet()` loads `get_settings().settings_encryption_key`, unwraps the `SecretStr`, and
   returns a `cryptography.fernet.Fernet` instance.
2. `encrypt_pat()`:
   - strips and validates non-empty input
   - encrypts UTF-8 bytes with Fernet
   - returns a string safe for JSON storage (Fernet output is already URL-safe base64 bytes; decode
     to text for storage)
3. `decrypt_pat()`:
   - validates the stored string
   - decrypts via the same Fernet instance
   - returns the raw PAT as `str`

### 5.2 Storage model in `app_settings`

Persist two logical settings rows:

1. `key = "bitbucket_config"`
   ```json
   {
     "base_url": "https://bitbucket.example.com",
     "username": "svc-archlens",
     "pat": "<encrypted>",
      "verify_ssl": true,
      "project_allowlist": ["ARCH", "PLATFORM"],
      "repo_allowlist": [
       {"project_key": "ARCH", "slug": "archlens-api"},
       {"project_key": "ARCH", "slug": "archlens-web"}
      ]
    }
   ```
2. `key = "scan_schedule"`
   ```json
   {
     "cron": "0 * * * *"
   }
   ```

Persistence rules:

- set `is_encrypted = true` on the `bitbucket_config` row when a PAT is present
- `scan_schedule` does not require encryption
- absence of PAT means `is_encrypted = false` is acceptable if the row is otherwise persisted

### 5.3 API masking rules

The API must **never** return the decrypted or encrypted PAT. Read responses expose only:

- `pat_configured: bool`

That flag is `True` when an encrypted PAT exists in the stored config, regardless of whether the
current request includes a PAT.

### 5.4 Keep-existing update semantics

`PUT /api/v1/settings/bitbucket` must preserve the currently stored encrypted PAT when the incoming
request contains `pat = null` or `pat = ""`.

Save logic:

1. load existing `bitbucket_config` if present
2. if request `pat` is non-empty → encrypt and replace
3. if request `pat` is empty/null and existing encrypted PAT exists → keep existing encrypted value
4. if request `pat` is empty/null and no stored PAT exists → persist no PAT and return
   `pat_configured=False`

This enables safe UI edits of non-secret fields without forcing users to re-enter credentials.

---

## 6. Settings Endpoints (`api/routes/settings.py`)

Create a dedicated authenticated router for Bitbucket settings management.

### 6.1 Routes

1. `GET /api/v1/settings/bitbucket`
   - returns `BitbucketSettingsResponse`
   - loads persisted config and masks the PAT
2. `PUT /api/v1/settings/bitbucket`
   - accepts `BitbucketSettingsUpdateRequest`
   - persists `bitbucket_config` and `scan_schedule`
   - returns `BitbucketSettingsSaveResponse`
3. `POST /api/v1/settings/bitbucket/test`
   - accepts the same request body shape used for saving, or a dedicated subset if preferred
   - does **not** persist settings
   - returns `BitbucketConnectionTestResponse`

### 6.2 Authentication

All three endpoints require existing bearer-token auth:

```python
Depends(get_current_user)
```

The subject value returned by `get_current_user()` can be ignored for now unless audit logging is
added later.

### 6.3 Save behavior

`PUT` should:

1. validate and normalize input via Pydantic
2. merge with any stored encrypted PAT per keep-existing rules
3. upsert `bitbucket_config`
4. upsert `scan_schedule`
5. return a response containing:
   - masked config representation
   - `saved: true`
   - any informational note if PAT was preserved rather than replaced

### 6.4 Load behavior

`GET` should return a predictable payload even if no config exists yet. Two acceptable patterns:

1. return defaults with `configured=False`, or
2. raise a 404/400-style application error

For this stream, prefer a **default object response** when possible because it simplifies frontend
settings rendering. However, downstream code that actually needs a connector may still treat missing
config as an error.

### 6.5 Error mapping

Route handlers should translate service exceptions into stable HTTP errors:

- missing config for an operation that requires it → `400`
- upstream connection/auth/SSL/network failure during test → `502`
- validation errors remain normal FastAPI/Pydantic `422` responses unless the service is raising a
  domain-specific missing-config error after validation

---

## 7. Bitbucket Catalog Endpoints (`api/routes/bitbucket.py`)

These endpoints let the UI browse Bitbucket contents using stored settings.

### 7.1 Routes

1. `GET /api/v1/bitbucket/projects?page=1&page_size=50`
2. `GET /api/v1/bitbucket/projects/{project_key}/repos?page=1&page_size=50`

### 7.2 Common behavior

Both endpoints:

- require bearer auth via `Depends(get_current_user)`
- load `bitbucket_config` from the database
- decrypt the stored PAT
- build an **ephemeral** `BitbucketDCConnector`
- call the appropriate connector method
- serialize DTOs into Pydantic response models

Do not cache connector instances globally in this phase. Creating them per request keeps startup
simple and avoids stale-credential edge cases.

### 7.3 Allowlist interaction

If allowlist filtering is part of the saved config:

- project listing may optionally be narrowed to the configured `project_allowlist`
- repository listing may optionally be narrowed to `repo_allowlist`

Implementation should favor server-side post-filtering after retrieval unless the upstream API can
efficiently constrain results without extra complexity. The key requirement is consistent frontend
behavior, not premature optimization.

### 7.4 Missing-config behavior

Catalog endpoints cannot function without persisted settings. If no valid stored config exists,
return `400` with a validation-style application error rather than attempting to infer env values at
request time.

---

## 8. Pydantic Schemas (`schemas/settings.py`)

All models should use Pydantic v2. Any response model derived from ORM instances should include:

```python
model_config = ConfigDict(from_attributes=True)
```

### 8.1 `RepoAllowlistItem`

```python
class RepoAllowlistItem(BaseModel):
    project_key: str = Field(min_length=1, max_length=255)
    slug: str = Field(min_length=1, max_length=255)
```

Validators:

- uppercase and strip `project_key`
- strip `slug`

### 8.2 `BitbucketSettingsResponse`

Represents masked persisted config:

```python
class BitbucketSettingsResponse(BaseModel):
    base_url: str | None = None
    username: str | None = None
    verify_ssl: bool = True
    pat_configured: bool = False
    project_allowlist: list[str] = Field(default_factory=list)
    repo_allowlist: list[RepoAllowlistItem] = Field(default_factory=list)
    scan_schedule_cron: str | None = None
```

### 8.3 `BitbucketSettingsUpdateRequest`

```python
class BitbucketSettingsUpdateRequest(BaseModel):
    base_url: str
    username: str
    pat: str | None = None
    verify_ssl: bool = True
    project_allowlist: list[str] = Field(default_factory=list)
    repo_allowlist: list[RepoAllowlistItem] = Field(default_factory=list)
    scan_schedule_cron: str | None = None
```

Validation rules:

1. **URL normalization**
   - strip whitespace
   - reject unsupported schemes
   - normalize trailing slash away
2. **Cron validation**
   - allow `None`
   - otherwise validate format with the same cron parser APScheduler will later use
3. **Allowlist dedup**
   - deduplicate `project_allowlist`
   - deduplicate `(project_key, slug)` pairs in `repo_allowlist`
4. **Uppercase project keys**
   - apply to both `project_allowlist` and nested repo allowlist items

### 8.4 `BitbucketSettingsSaveResponse`

```python
class BitbucketSettingsSaveResponse(BaseModel):
    saved: bool = True
    settings: BitbucketSettingsResponse
```

An optional `message: str | None = None` field is acceptable if implementation wants to indicate
that the existing PAT was preserved.

### 8.5 `BitbucketConnectionTestResponse`

```python
class BitbucketConnectionTestResponse(BaseModel):
    connected: bool
    server_version: str | None = None
    projects_visible: int = 0
```

### 8.6 Catalog item schemas

```python
class BitbucketProjectItem(BaseModel):
    id: str
    key: str
    name: str
    description: str | None = None


class BitbucketRepoItem(BaseModel):
    id: str
    project_key: str
    slug: str
    name: str
    description: str | None = None
    default_branch: str | None = None
    clone_url: str | None = None
```

### 8.7 Paginated responses

```python
class BitbucketProjectListResponse(BaseModel):
    items: list[BitbucketProjectItem]
    page: int
    page_size: int
    total: int


class BitbucketRepoListResponse(BaseModel):
    items: list[BitbucketRepoItem]
    page: int
    page_size: int
    total: int
```

---

## 9. Bootstrap Flow

On first startup, the application should seed settings from environment variables through a
lifespan-invoked helper named `bootstrap_bitbucket_settings_from_env()`.

### 9.1 Startup sequence

1. `main.py` lifespan starts.
2. App logging/config is initialized as it is today.
3. `bootstrap_bitbucket_settings_from_env()` is called before yielding control.
4. The helper opens an `AsyncSession`, checks for existing `app_settings.key == "bitbucket_config"`,
   and exits early if found.

### 9.2 Bootstrap rules

1. If DB already has `bitbucket_config`, **skip** bootstrap entirely.
2. If env contains complete credentials:
   - `ARCHLENS_BITBUCKET_BASE_URL`
   - `ARCHLENS_BITBUCKET_USERNAME`
   - `ARCHLENS_BITBUCKET_PAT`
   then encrypt the PAT and persist `bitbucket_config`.
3. If env contains `ARCHLENS_SCAN_SCHEDULE_CRON`, persist `scan_schedule`.
4. If env contains only a partial Bitbucket config, log a warning and skip persistence rather than
   saving a broken record.

### 9.3 Why bootstrap exists

This supports containerized deployments and local developer startup where operators already provide
secrets through env vars. Database persistence then becomes the single source of truth after first
boot, while still allowing the UI to modify settings later.

---

## 10. Connection Test Flow

The connection-test endpoint should validate credentials without mutating stored settings.

### 10.1 Flow steps

1. Validate request schema.
2. Merge with the stored PAT if the incoming `pat` is empty or null.
3. Build an ephemeral connector from the effective request values.
4. Call `GET /rest/api/1.0/application-properties`.
5. Extract the server version from the response.
6. Count visible projects by performing a lightweight `list_projects()` call.
7. Return:
   ```json
   {
     "connected": true,
     "server_version": "8.x",
     "projects_visible": 24
   }
   ```

### 10.2 Non-persistence rule

Under no circumstance should `POST /settings/bitbucket/test` update `app_settings`. It is a pure
validation/probing endpoint.

### 10.3 Count strategy

If Bitbucket does not expose a cheap exact total for visible projects, it is acceptable to use the
translated pagination total from the first page response. The endpoint’s purpose is setup
verification, not analytics-grade counting precision.

---

## 11. Error Handling

All route handlers should consistently translate domain errors into HTTP responses with stable error
codes.

| Exception | HTTP status | Error code |
|---|---:|---|
| `SCMAuthenticationError` | 502 | `BITBUCKET_AUTH_FAILED` |
| `SCMNetworkError` | 502 | `BITBUCKET_CONNECTION_FAILED` |
| `SCMSslError` | 502 | `BITBUCKET_CONNECTION_FAILED` |
| missing config / invalid effective settings | 400 | `VALIDATION_ERROR` |
| `SCMNotFoundError` | 404 | provider-specific not-found code or generic detail |

Implementation guidance:

1. Keep route-level error mapping centralized in helpers where possible to avoid repeated
   `try/except` blocks.
2. Preserve internal logs with exception context.
3. Return concise client-facing messages such as:
   - `"Bitbucket authentication failed"`
   - `"Unable to connect to Bitbucket"`
   - `"Bitbucket settings are not configured"`
4. Never include decrypted PATs, auth headers, or full upstream URLs containing embedded secrets in
   either logs or responses.

---

## 12. Testing Strategy

Testing should follow the repository’s existing `pytest` and async-testing patterns.

### 12.1 Unit tests

Add focused unit tests for:

1. schema validators
   - base URL normalization
   - cron acceptance/rejection
   - project-key uppercasing
   - allowlist deduplication
2. Fernet roundtrip
   - `encrypt_pat()`/`decrypt_pat()` symmetry
   - invalid encrypted payload handling
3. pagination translation
   - page 1 / page N conversion to Bitbucket `start`
   - inferred `total` calculations
4. clone command builder
   - branch/no-branch variants
   - sanitized failure reporting

### 12.2 API tests

Add API/integration coverage for:

1. masked PAT on GET
2. save/update behavior
3. keep-existing PAT semantics when `pat` is omitted or empty
4. connection test success
5. connection test auth/network failure mapping
6. project listing success/failure
7. repo listing success/failure

### 12.3 Tooling and fixtures

- Use `respx` to mock `httpx` calls to Bitbucket endpoints.
- Reuse existing `conftest.py` fixtures for authenticated API clients and database sessions.
- Prefer deterministic fixture data rather than depending on live Bitbucket instances.

---

## 13. Implementation Order

Implement in this sequence to keep dependencies flowing one way:

1. `services/scm.py`
   - no dependencies
   - establishes DTOs, ABC, and errors
2. `schemas/settings.py`
   - no service dependencies
   - establishes request/response contracts early
3. `services/bitbucket.py` encryption helpers
   - depends on `core/config`
4. `services/bitbucket.py` settings persistence
   - depends on `db/models` and async DB usage
5. `services/bitbucket.py` `BitbucketDCConnector`
   - depends on `services/scm.py`
6. `api/routes/settings.py`
   - depends on schemas plus Bitbucket settings service logic
7. `api/routes/bitbucket.py`
   - depends on schemas plus connector/service logic
8. `main.py` modifications
   - depends on completed route modules and bootstrap helper
9. Tests
   - add unit tests first for helpers/validators
   - add API tests last once routing is wired

This order keeps the abstraction and schema surfaces stable before route implementation starts, and
it makes it straightforward for Stream B to consume a finished connector contract.
