## Phase 0 — Backend Scaffold Implementation Specification (`apps/api`)

This section defines the **exact Phase 0 backend scaffold** for `apps/api`. Scope is **foundation only**: package layout, configuration, database plumbing, auth scaffold, worker heartbeat, Alembic setup, and health/auth endpoints. **No business logic** beyond scaffolding contracts.

---

## 0. Version Baseline and Conventions

Use these implementation conventions throughout Phase 0:

- **Python**: `3.11+`
- **FastAPI**: modern lifespan API (`lifespan=`), not deprecated startup/shutdown event decorators
- **Pydantic**: v2 APIs only
- **SQLAlchemy**: 2.0-style ORM with `Mapped[...]`, `mapped_column()`, `AsyncSession`
- **Alembic**: metadata-driven migrations, naming conventions enabled
- **PostgreSQL**: primary and only datastore
- **Auth**: shared app token scaffold only
- **Worker**: process-local async loop, no Celery/Redis
- **Logging**: `structlog` JSON output
- **Tests**: `pytest` + `pytest-asyncio`, async fixtures

Important implementation rules:

1. **Keep API and worker in the same Python package**: `src/archlens/`.
2. **Do not introduce service logic** in Phase 0.
3. **Use async DB access in runtime code**, but **Alembic must use the sync driver URL**.
4. **Fail fast on invalid env config** during startup.
5. **All imports and signatures below are normative** unless implementation requires a small compatibility adjustment.

---

## 1. Required Package/File Layout

```text
apps/api/
├── src/archlens/
│   ├── __init__.py
│   ├── main.py
│   ├── worker_main.py
│   ├── worker_healthcheck.py
│   ├── api/
│   │   ├── __init__.py
│   │   └── routes/
│   │       ├── __init__.py
│   │       └── health.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py
│   │   ├── db.py
│   │   ├── logging.py
│   │   └── security.py
│   ├── db/
│   │   ├── __init__.py
│   │   ├── models.py
│   │   ├── repositories.py
│   │   └── migrations/
│   │       ├── env.py
│   │       ├── script.py.mako
│   │       └── versions/
│   │           └── 202603290001_initial_schema.py
│   ├── schemas/
│   │   ├── __init__.py
│   │   └── common.py
│   └── services/
│       ├── __init__.py
│       └── analysis/
│           └── __init__.py
├── tests/
│   ├── __init__.py
│   ├── conftest.py
│   ├── unit/
│   │   └── __init__.py
│   ├── integration/
│   │   └── __init__.py
│   ├── api/
│   │   └── __init__.py
│   └── golden/
│       └── __init__.py
├── pyproject.toml
├── alembic.ini
└── pytest.ini
```

---

## 2. `pyproject.toml` — Exact Phase 0 Content

Use a modern PEP 621 project file with `setuptools` build backend and `src/` layout.

> Note: `psycopg2-binary` is included because the plan explicitly requires it for migration-time sync connectivity.

```toml
[build-system]
requires = ["setuptools>=80.0.0", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "archlens"
version = "0.1.0"
description = "ArchLens backend scaffold"
readme = "README.md"
requires-python = ">=3.11"
dependencies = [
    "fastapi[standard]==0.135.2",
    "uvicorn[standard]==0.42.0",
    "sqlalchemy[asyncio]==2.0.48",
    "asyncpg==0.31.0",
    "psycopg2-binary==2.9.11",
    "alembic==1.18.4",
    "pydantic==2.12.5",
    "pydantic-settings==2.13.1",
    "python-jose[cryptography]==3.5.0",
    "cryptography==46.0.6",
    "structlog==25.5.0",
  "detect-secrets==1.5.0",
  "httpx==0.28.1",
    "apscheduler==3.11.2",
]

[project.optional-dependencies]
dev = [
    "pytest==9.0.2",
    "pytest-asyncio==1.3.0",
    "pytest-cov==7.1.0",
    "respx==0.22.0",
  "factory-boy==3.3.3",
    "ruff==0.15.8",
    "mypy==1.19.1",
]

[tool.setuptools]
package-dir = {"" = "src"}

[tool.setuptools.packages.find]
where = ["src"]

[tool.ruff]
line-length = 100
target-version = "py311"

[tool.ruff.lint]
select = ["E", "F", "I", "B", "UP", "N", "ASYNC"]

[tool.ruff.format]
quote-style = "double"
indent-style = "space"

[tool.mypy]
python_version = "3.11"
strict = true
plugins = []
warn_unused_configs = true
disallow_any_generics = true
no_implicit_optional = true
check_untyped_defs = true

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
```

### Notes / gotchas

- `fastapi[standard]` already brings common runtime extras; **still keep explicit `uvicorn[standard]`** because the plan requires it.
- `apscheduler` is pinned to the latest stable 3.x release for Phase 0. Scheduler wiring is still deferred, so there is no upside in carrying a 4.x alpha into the scaffold.
- Version pins above were refreshed against PyPI on 2026-03-29.
- No console entry points in Phase 0.
- If repo has no `README.md`, either add one or temporarily remove `readme` to avoid packaging warnings.

---

## 3. `src/archlens/core/config.py` — Pydantic Settings

### Purpose

Centralized runtime configuration using `pydantic-settings.BaseSettings`, with:
- environment-variable loading,
- fail-fast validation,
- strong typing,
- computed helpers where useful.

### Exact imports

```python
from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
```

### Required implementation

```python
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
```

Add cached accessor:

```python
from functools import lru_cache

@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
```

### Key implementation details

- Use `alias="DB_URL"` etc. because `env_prefix="ARCHLENS_"` means `db_url` maps to `ARCHLENS_DB_URL`.
- Use `SecretStr` for secret-bearing fields.
- `workdir` should be a `Path`, not a raw string.
- `cors_allow_origins` is optional but recommended because `main.py` needs configurable CORS; keep default `["*"]` for dev.
- Do **not** eagerly instantiate `Settings()` at import time in many modules if you can avoid it; use `get_settings()` to keep import order predictable.

### Official-pattern notes

- In **Pydantic v2**, settings belong in `pydantic-settings`, not base `pydantic`.
- Use `SettingsConfigDict`, not old v1 `class Config`.
- `field_validator` replaces v1 `validator`.

### Gotchas

- If a list env var is used (`CORS_ALLOW_ORIGINS`), deployment must provide valid JSON, for example:
  ```bash
  ARCHLENS_CORS_ALLOW_ORIGINS='["http://localhost:3000"]'
  ```
- `SecretStr` must be unwrapped with `.get_secret_value()` before comparison or logging decisions.
- Never log secret values.

---

## 4. `src/archlens/core/db.py` — SQLAlchemy Async Runtime Setup

### Exact imports

```python
from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from archlens.core.config import get_settings
```

### Required module contents

```python
settings = get_settings()

engine = create_async_engine(
    settings.db_url,
    echo=False,
    pool_pre_ping=True,
)

SessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with SessionLocal() as session:
        yield session
```

Optional helper for app shutdown:

```python
async def dispose_engine() -> None:
    await engine.dispose()
```

### Key implementation details

- Use runtime async URL, e.g.:
  ```text
  postgresql+asyncpg://...
  ```
- `pool_pre_ping=True` is important to avoid stale pooled connections in long-running app/worker processes.
- `expire_on_commit=False` is the standard async FastAPI pattern to avoid unexpected lazy loads after commit.
- `get_db()` must yield `AsyncSession` for FastAPI DI.

### Mandatory documentation note in file

Add a module docstring or comment stating:

```python
"""
Runtime application code uses ARCHLENS_DB_URL (asyncpg).
Alembic migrations use ARCHLENS_MIGRATION_DB_URL with a sync driver (psycopg2).
Do not use the async runtime engine inside Alembic env.py.
"""
```

### Official-pattern notes

- SQLAlchemy 2.0 async docs recommend `create_async_engine()` + `async_sessionmaker()`.
- Dependency injection should expose a per-request `AsyncSession`, not a global shared session.

### Gotchas

- Never pass the `asyncpg` URL to sync Alembic operations.
- Avoid creating sessions at import time.
- If models use server defaults, call `await session.refresh(obj)` after commit when needed later.

---

## 5. `src/archlens/core/security.py` — Shared Token Auth

### Exact imports

```python
from __future__ import annotations

import hmac

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from archlens.core.config import get_settings
```

### Required module contents

```python
bearer_scheme = HTTPBearer(auto_error=False)

def verify_token(token: str) -> str:
    settings = get_settings()
    expected_token = settings.app_token.get_secret_value()

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token",
        )

    if not hmac.compare_digest(token, expected_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid bearer token",
        )

    return "mvp-admin"


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization header",
        )

    if credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication scheme",
        )

    return verify_token(credentials.credentials)
```

### Route contract behavior

- `verify_token(token: str) -> str`
  - returns `"mvp-admin"` on success
  - raises `HTTPException(401)` on failure
- `get_current_user(...) -> str`
  - extracts bearer token from `Authorization`
  - validates it
  - returns subject string

### Key implementation details

- Use `hmac.compare_digest()` for constant-time comparison.
- `HTTPBearer(auto_error=False)` gives control over error messages.
- Do not decode JWTs in Phase 0 even though `python-jose` is installed; Phase 0 contract is shared-token auth.

### Gotchas

- `HTTPBearer` only parses the header; actual token validation remains your responsibility.
- Do not return the configured token in logs or exception details.
- `python-jose` is present for future phases; do not over-engineer JWT issuance now.

---

## 6. `src/archlens/core/logging.py` — Structured JSON Logging

### Exact imports

```python
from __future__ import annotations

import logging
import sys
from contextvars import ContextVar
from typing import Any

import structlog
```

### Required module contents

```python
request_id_context: ContextVar[str | None] = ContextVar("request_id", default=None)

def add_request_id(
    logger: Any,
    method_name: str,
    event_dict: dict[str, Any],
) -> dict[str, Any]:
    request_id = request_id_context.get()
    if request_id:
        event_dict["request_id"] = request_id
    return event_dict


def configure_logging(log_level: str) -> None:
    timestamper = structlog.processors.TimeStamper(fmt="iso", utc=True)

    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, log_level.upper(), logging.INFO),
    )

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            add_request_id,
            structlog.stdlib.add_log_level,
            timestamper,
            structlog.processors.JSONRenderer(),
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    return structlog.get_logger(name)
```

### Key implementation details

- Output must be JSON, one event per line, suitable for container logs.
- Support request-scoped correlation via `ContextVar`.
- App middleware should set/reset `request_id_context`.

### Recommended request ID middleware pattern

```python
import uuid
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        token = request_id_context.set(request_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            request_id_context.reset(token)
```

### Official-pattern notes

- `structlog` works best when stdlib logging is configured first.
- Context-local request IDs should use `ContextVar`, not thread locals.

### Gotchas

- Do not double-configure logging during tests; if needed, make `configure_logging()` idempotent.
- If using `uvicorn`, its own access logs are separate unless explicitly integrated.

---

## 7. `src/archlens/db/models.py` — Canonical ORM Models

### Exact imports

```python
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, MetaData, Numeric, String, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
```

### Naming convention metadata

```python
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

metadata = MetaData(naming_convention=NAMING_CONVENTION)

class Base(DeclarativeBase):
    metadata = metadata
```

### Model specifications

#### `Node`

```python
class Node(Base):
    __tablename__ = "nodes"

    id: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[str] = mapped_column(String(100), index=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    repo_id: Mapped[str | None] = mapped_column(String(255), index=True, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
```

#### `NodeAlias`

```python
class NodeAlias(Base):
    __tablename__ = "node_aliases"

    id: Mapped[int] = mapped_column(primary_key=True)
    node_id: Mapped[int] = mapped_column(ForeignKey("nodes.id", ondelete="CASCADE"), index=True)
    alias: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_alias: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    source: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    node: Mapped[Node] = relationship()
```

#### `ScanJob`

```python
class ScanJob(Base):
    __tablename__ = "scan_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    trigger_type: Mapped[str] = mapped_column(String(50), nullable=False)
    parameters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    total_repos: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    scanned: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_log: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
```

#### `ScanRepoStatus`

```python
class ScanRepoStatus(Base):
    __tablename__ = "scan_repo_statuses"

    id: Mapped[int] = mapped_column(primary_key=True)
    scan_job_id: Mapped[int] = mapped_column(ForeignKey("scan_jobs.id", ondelete="CASCADE"), index=True)
    repo_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    project_key: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    repo_slug: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    repo_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    branch: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    error_msg: Mapped[str | None] = mapped_column(Text, nullable=True)
    warnings: Mapped[list[str]] = mapped_column(JSON, default=list)
    retries: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    scan_job: Mapped[ScanJob] = relationship()
```

#### `Edge`

```python
class Edge(Base):
    __tablename__ = "edges"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("nodes.id", ondelete="CASCADE"), index=True)
    target_id: Mapped[int] = mapped_column(ForeignKey("nodes.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    first_seen_scan_id: Mapped[int | None] = mapped_column(ForeignKey("scan_jobs.id"), nullable=True)
    last_seen_scan_id: Mapped[int | None] = mapped_column(ForeignKey("scan_jobs.id"), nullable=True)
    curation_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    curated_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    curated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    source: Mapped[Node] = relationship(foreign_keys=[source_id])
    target: Mapped[Node] = relationship(foreign_keys=[target_id])
```

#### `AppSetting`

```python
class AppSetting(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(255), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    is_encrypted: Mapped[bool] = mapped_column(default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
```

### Important implementation details

- Use attribute names `metadata_json` for ORM fields mapped to SQL column name `"metadata"` because `metadata` is reserved on declarative models.
- Use `JSON`, not PostgreSQL-specific `JSONB`, unless the canonical DDL explicitly requires `JSONB`.
- Keep enums as `String(...)` in Phase 0 unless the DDL explicitly requires Postgres enums.
- Add indexes in ORM for fields heavily used by health/worker/scan queries.

### Recommended table-level constraints

Add uniqueness/indexes where obvious:

```python
from sqlalchemy import Index, UniqueConstraint
```

Examples:
- `UniqueConstraint("node_id", "alias", name="uq_node_aliases_node_id_alias")`
- `Index("ix_edges_source_target_type", "source_id", "target_id", "type")`

### Gotchas

- `default=dict` / `default=list` is correct; do not use `{}` or `[]`.
- `onupdate=func.now()` is ORM-side SQL expression generation; initial migration should also use server defaults where useful.
- Avoid naming a Python attribute `metadata`.

---

## 8. `src/archlens/db/repositories.py`

### Purpose

Placeholder only; no repository logic in Phase 0.

### Exact contents

```python
"""
Repository layer placeholder for future phases.
Phase 0 intentionally keeps data access close to routes/services where needed.
"""
```

No classes or functions required yet.

---

## 9. `src/archlens/schemas/common.py` — Shared Response Models

### Exact imports

```python
from __future__ import annotations

from pydantic import BaseModel, ConfigDict
```

### Required schemas

```python
class HealthLiveResponse(BaseModel):
    status: str


class HealthReadyResponse(BaseModel):
    status: str
    database: str
    worker: str


class AuthTokenRequest(BaseModel):
    token: str


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class AuthMeResponse(BaseModel):
    authenticated: bool
    subject: str

    model_config = ConfigDict(from_attributes=True)
```

### Notes

- Use Pydantic response models for all routes, even simple health endpoints.
- Keep request/response models in `schemas/`, not in route modules.

---

## 10. `src/archlens/api/routes/health.py` — Health + Auth Routes

### Exact imports

```python
from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from archlens.core.config import get_settings
from archlens.core.db import get_db
from archlens.core.security import get_current_user, verify_token
from archlens.db.models import AppSetting
from archlens.schemas.common import (
    AuthMeResponse,
    AuthTokenRequest,
    AuthTokenResponse,
    HealthLiveResponse,
    HealthReadyResponse,
)
```

### Router definition

```python
router = APIRouter(tags=["health", "auth"])
```

### Required route signatures

```python
@router.get("/health/live", response_model=HealthLiveResponse)
async def health_live() -> HealthLiveResponse:
    ...


@router.get("/health/ready", response_model=HealthReadyResponse)
async def health_ready(
    db: AsyncSession = Depends(get_db),
) -> HealthReadyResponse:
    ...


@router.post("/auth/token", response_model=AuthTokenResponse)
async def auth_token(payload: AuthTokenRequest) -> AuthTokenResponse:
    ...


@router.get("/auth/me", response_model=AuthMeResponse)
async def auth_me(
    subject: str = Depends(get_current_user),
) -> AuthMeResponse:
    ...
```

### Required implementation details

#### `/health/live`

```python
return HealthLiveResponse(status="ok")
```

#### `/health/ready`

Must validate both:
1. DB connectivity
2. worker heartbeat freshness

Recommended implementation pattern:

```python
await db.execute(select(1))

setting = await db.get(AppSetting, "worker_heartbeat")
if setting is None:
    return HealthReadyResponse(status="degraded", database="ok", worker="missing")

settings = get_settings()

try:
    heartbeat = datetime.fromisoformat(setting.value)
except ValueError as exc:
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Invalid worker heartbeat format",
    ) from exc

age_seconds = (datetime.now(UTC) - heartbeat).total_seconds()
worker_status = "ok" if age_seconds <= settings.ready_heartbeat_ttl_sec else "stale"
overall_status = "ok" if worker_status == "ok" else "degraded"

if overall_status != "ok":
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail={
            "status": overall_status,
            "database": "ok",
            "worker": worker_status,
        },
    )

return HealthReadyResponse(status="ok", database="ok", worker="ok")
```

#### `/auth/token`

Contract: validate shared token and return it as bearer token.

```python
subject = verify_token(payload.token)
return AuthTokenResponse(access_token=payload.token, token_type="bearer")
```

`subject` may be unused except as validation side effect; acceptable in Phase 0.

#### `/auth/me`

```python
return AuthMeResponse(authenticated=True, subject=subject)
```

### Gotchas

- Returning 503 from `/health/ready` is correct when dependencies are unavailable/stale.
- Do not require auth for health routes.
- `POST /auth/token` is intentionally simplistic in Phase 0.

---

## 11. `src/archlens/main.py` — FastAPI App Entry

### Exact imports

```python
from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from archlens.api.routes.health import router as health_router
from archlens.core.config import get_settings
from archlens.core.db import dispose_engine
from archlens.core.logging import configure_logging, get_logger, request_id_context
```

### Lifespan pattern

Use the official FastAPI lifespan approach:

```python
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = get_logger(__name__)

    logger.info("app_starting")
    _ = settings  # forces validation
    yield
    logger.info("app_stopping")
    await dispose_engine()
```

### App factory

```python
def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="ArchLens API",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )

    @app.middleware("http")
    async def add_request_id(request: Request, call_next) -> Response:
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        token = request_id_context.set(request_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            request_id_context.reset(token)

    app.include_router(health_router, prefix="/api/v1")
    return app


app = create_app()
```

### Key implementation details

- Use an app factory even if only `app = create_app()` is exported; this improves testability.
- The lifespan function should force settings resolution so invalid env vars fail on startup.
- CORS default `["*"]` is allowed in dev scaffold, but keep configurable.

### Official-pattern notes

- Use `lifespan=` instead of deprecated `@app.on_event("startup")`.
- Function-based HTTP middleware is sufficient for request ID injection here.

### Gotchas

- Middleware order matters; CORS should be added before route handling.
- If tests override settings, cached `get_settings()` may need clearing.

---

## 12. `src/archlens/worker_main.py` — Worker Entry Point

### Exact imports

```python
from __future__ import annotations

import asyncio
import signal
from datetime import UTC, datetime

from sqlalchemy import select

from archlens.core.config import get_settings
from archlens.core.db import SessionLocal, dispose_engine
from archlens.core.logging import configure_logging, get_logger
from archlens.db.models import AppSetting
```

### Required functions/signatures

```python
async def write_heartbeat() -> None:
    ...


async def run_worker() -> None:
    ...


def main() -> None:
    asyncio.run(run_worker())
```

### Required implementation pattern

```python
async def write_heartbeat() -> None:
    timestamp = datetime.now(UTC).isoformat()

    async with SessionLocal() as session:
        existing = await session.get(AppSetting, "worker_heartbeat")
        if existing is None:
            session.add(
                AppSetting(
                    key="worker_heartbeat",
                    value=timestamp,
                    is_encrypted=False,
                )
            )
        else:
            existing.value = timestamp

        await session.commit()
```

Main loop with graceful shutdown:

```python
async def run_worker() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = get_logger(__name__)

    stop_event = asyncio.Event()

    def handle_shutdown() -> None:
        logger.info("worker_shutdown_requested")
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, handle_shutdown)
        except NotImplementedError:
            # Windows compatibility fallback
            signal.signal(sig, lambda *_args: handle_shutdown())

    logger.info("worker_starting")
    await write_heartbeat()

    while not stop_event.is_set():
        await asyncio.sleep(settings.worker_heartbeat_interval_sec)
        await write_heartbeat()
        logger.info("worker_heartbeat_written")

    logger.info("worker_stopping")
    await dispose_engine()
```

### Key implementation details

- Worker writes heartbeat into `app_settings(key='worker_heartbeat')`.
- Value format should be ISO 8601 UTC string via `datetime.now(UTC).isoformat()`.
- Keep worker logic minimal; no scheduler loop yet.

### Gotchas

- Signal handling differs on Windows; use fallback.
- Ensure `dispose_engine()` is called on exit.
- Avoid holding one long-lived transaction/session across the whole loop.

---

## 13. `src/archlens/worker_healthcheck.py` — Docker Healthcheck Script

### Exact imports

```python
from __future__ import annotations

import asyncio
import sys
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from archlens.core.config import get_settings
from archlens.core.db import SessionLocal, dispose_engine
from archlens.db.models import AppSetting
```

### Required functions/signatures

```python
async def check_worker_health() -> int:
    ...


def main() -> None:
    raise SystemExit(asyncio.run(check_worker_health()))
```

### Required implementation pattern

```python
async def check_worker_health() -> int:
    settings = get_settings()

    try:
        async with SessionLocal() as session:
            setting = await session.get(AppSetting, "worker_heartbeat")
            if setting is None:
                return 1

            heartbeat = datetime.fromisoformat(setting.value)
            age_seconds = (datetime.now(UTC) - heartbeat).total_seconds()

            return 0 if age_seconds <= settings.ready_heartbeat_ttl_sec else 1
    except Exception:
        return 1
    finally:
        await dispose_engine()
```

### Behavior

- Exit code `0` => healthy
- Exit code `1` => unhealthy

### Gotchas

- Do not print secrets or traceback noise in Docker healthcheck unless explicitly desired.
- Use same TTL logic as `/health/ready`.

---

## 14. Alembic Configuration

---

### 14.1 `alembic.ini`

Use repo-local script location and env-substituted sync URL.

```ini
[alembic]
script_location = src/archlens/db/migrations
prepend_sys_path = .
sqlalchemy.url = %(ARCHLENS_MIGRATION_DB_URL)s

[loggers]
keys = root,sqlalchemy,alembic

[handlers]
keys = console

[formatters]
keys = generic

[logger_root]
level = WARN
handlers = console

[logger_sqlalchemy]
level = WARN
handlers =
qualname = sqlalchemy.engine

[logger_alembic]
level = INFO
handlers = console
qualname = alembic

[handler_console]
class = StreamHandler
args = (sys.stderr,)
level = NOTSET
formatter = generic

[formatter_generic]
format = %(levelname)-5.5s [%(name)s] %(message)s
```

### Important note

At runtime, invocation should export `ARCHLENS_MIGRATION_DB_URL` before running Alembic, for example:

```bash
ARCHLENS_MIGRATION_DB_URL=postgresql+psycopg2://... alembic upgrade head
```

---

### 14.2 `src/archlens/db/migrations/env.py`

### Exact imports

```python
from __future__ import annotations

from logging.config import fileConfig
import os

from alembic import context
from sqlalchemy import engine_from_config, pool

from archlens.db.models import Base
```

### Required implementation pattern

```python
config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

migration_db_url = os.environ["ARCHLENS_MIGRATION_DB_URL"]
config.set_main_option("sqlalchemy.url", migration_db_url)
```

Offline/online functions:

```python
def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
        )

        with context.begin_transaction():
            context.run_migrations()
```

Dispatch:

```python
if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
```

### Important clarification

The request mentions “async support using `async_engine_from_config` pattern BUT note sync URL.”
For **this Phase 0 scaffold**, prefer the **sync Alembic env** above because:

- the migration URL is explicitly sync (`psycopg2`)
- Alembic’s async template is useful when the driver itself is async
- using sync env for sync URL is simpler and more robust

If the team insists on async-template parity, the async env can still be used with a sync URL adapter, but that adds unnecessary complexity for Phase 0.

### Gotchas

- `target_metadata` must come from the declarative base that carries naming conventions.
- `compare_type=True` and `compare_server_default=True` help autogenerate drift correctly.
- Do not import the runtime async engine here.

---

### 14.3 `script.py.mako`

Use standard Alembic template; no customization required in Phase 0.

---

### 14.4 Initial migration — `202603290001_initial_schema.py`

### Exact imports

```python
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
```

### Revision identifiers

```python
revision = "202603290001"
down_revision = None
branch_labels = None
depends_on = None
```

### `upgrade()` requirements

Create:
- `nodes`
- `node_aliases`
- `scan_jobs`
- `scan_repo_statuses`
- `edges`
- `app_settings`

Recommended exact pattern:

```python
def upgrade() -> None:
    op.create_table(
        "nodes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("type", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("repo_id", sa.String(length=255), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_nodes_type", "nodes", ["type"])
    op.create_index("ix_nodes_name", "nodes", ["name"])
    op.create_index("ix_nodes_repo_id", "nodes", ["repo_id"])
```

Repeat similarly for other tables. Important indexes:
- `node_aliases.node_id`
- `node_aliases.normalized_alias`
- `scan_jobs.status`
- `scan_repo_statuses.scan_job_id`
- `scan_repo_statuses.status`
- `scan_repo_statuses.project_key`
- `scan_repo_statuses.repo_slug`
- `edges.source_id`
- `edges.target_id`
- `edges.type`
- `edges.status`
- composite `(source_id, target_id, type)`

### `downgrade()` requirements

Drop indexes then tables in reverse dependency order.

### Gotchas

- For PostgreSQL JSON defaults, use SQL text expressions compatible with Postgres.
- Ensure table/constraint names align with naming conventions.
- If canonical DDL later specifies `JSONB`, change both ORM and migration consistently.

---

## 15. `pytest.ini`

Use:

```ini
[pytest]
asyncio_mode = auto
testpaths = tests
pythonpath = src
```

### Notes

- `pythonpath = src` is convenient for local pytest execution.
- If the team prefers environment-managed paths only, this can be omitted, but Phase 0 scaffold benefits from it.

---

## 16. `tests/conftest.py` — Async Test Plumbing

### Exact imports

```python
from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from archlens.main import create_app
```

### Required fixture structure

```python
TEST_DATABASE_URL = "postgresql+asyncpg://postgres:postgres@localhost:5432/archlens_test"
```

#### Engine/session fixtures

```python
@pytest_asyncio.fixture(scope="session")
async def test_engine():
    engine = create_async_engine(TEST_DATABASE_URL, echo=False, pool_pre_ping=True)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def db_session(test_engine) -> AsyncIterator[AsyncSession]:
    session_factory = async_sessionmaker(
        test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    async with session_factory() as session:
        yield session
        await session.rollback()
```

#### App/client fixtures

```python
@pytest.fixture
def app():
    return create_app()


@pytest_asyncio.fixture
async def client(app) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        yield async_client
```

### Required override pattern

Tests that hit DB-backed routes should override `get_db`:

```python
from archlens.core.db import get_db

@app.dependency_overrides[get_db] = override_get_db
```

Where:

```python
async def override_get_db():
    yield db_session
```

### Factory fixtures

If Phase 0 includes factory scaffolding, add placeholders using `factory-boy`, e.g. a `NodeFactory` later. For now, define a simple fixture module pattern, but do not invent domain data beyond canonical tables unless needed by tests.

### Gotchas

- Avoid mixing sync `TestClient` with async route tests when already standardizing on async stack.
- `ASGITransport` + `AsyncClient` is the current `httpx`/FastAPI-compatible pattern.
- If settings are cached via `lru_cache`, tests may need:
  ```python
  from archlens.core.config import get_settings
  get_settings.cache_clear()
  ```

---

## 17. `src/archlens/__init__.py` and package `__init__.py` files

All `__init__.py` files should exist, but stay minimal.

Example:

```python
__all__ = []
```

For router packages:

```python
from archlens.api.routes.health import router

__all__ = ["router"]
```

Keep exports explicit if used elsewhere.

---

## 18. Route Summary and API Contracts

### `GET /api/v1/health/live`
Response:

```json
{"status": "ok"}
```

- no auth
- no DB dependency

### `GET /api/v1/health/ready`
Success response:

```json
{
  "status": "ok",
  "database": "ok",
  "worker": "ok"
}
```

Failure response should be HTTP `503`.

### `POST /api/v1/auth/token`
Request:

```json
{"token": "shared-app-token"}
```

Response:

```json
{
  "access_token": "shared-app-token",
  "token_type": "bearer"
}
```

### `GET /api/v1/auth/me`
Response:

```json
{
  "authenticated": true,
  "subject": "mvp-admin"
}
```

Requires:
```http
Authorization: Bearer <ARCHLENS_APP_TOKEN>
```

---

## 19. Implementation Order for Agents

Implement in this order to minimize dependency churn:

1. `pyproject.toml`, `pytest.ini`, package dirs
2. `core/config.py`
3. `core/logging.py`
4. `core/db.py`
5. `db/models.py`
6. `schemas/common.py`
7. `core/security.py`
8. `api/routes/health.py`
9. `main.py`
10. `alembic.ini` + `migrations/env.py`
11. initial migration
12. `worker_main.py`
13. `worker_healthcheck.py`
14. `tests/conftest.py`

---

## 20. Final Phase 0 Acceptance Criteria

Phase 0 backend scaffold is complete when all of the following are true:

- `uvicorn archlens.main:app` starts successfully with valid env vars
- invalid placeholder `ARCHLENS_APP_TOKEN` fails startup immediately
- `GET /api/v1/health/live` returns 200
- `GET /api/v1/health/ready` checks DB + heartbeat freshness
- `POST /api/v1/auth/token` validates shared token
- `GET /api/v1/auth/me` requires bearer auth and returns `"mvp-admin"`
- `python -m archlens.worker_main` writes/upserts `worker_heartbeat`
- `python -m archlens.worker_healthcheck` exits `0/1` correctly
- Alembic upgrade creates all canonical tables
- pytest async fixtures load and support API/integration tests

If you want, I can next turn this into a **copy-pasteable `initial-plan.md` section** or generate the **actual scaffold files**.