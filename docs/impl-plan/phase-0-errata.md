# Phase 0 — Review Errata & Required Fixes

> **Reviewers**: GPT-5.4, Claude Sonnet 4.6, Claude Opus 4.6
> **Status**: Issues identified during multi-model cross-review. All issues below **MUST** be fixed during implementation — they are NOT suggestions.

---

## Critical Issues (will cause failures if not fixed)

### E1. All entity primary keys must be TEXT, not INTEGER
**Affects**: `phase-0-backend-scaffold.md` §7 — all ORM models + §14.4 migration
**Found by**: Sonnet 4.6, GPT-5.4 (consensus)

The backend scaffold declares `id: Mapped[int] = mapped_column(primary_key=True)` on all models. The canonical DDL uses `id TEXT PRIMARY KEY` everywhere. The application uses semantic string IDs (`svc:orders-service`, `repo:ARCH/orders-service`, `scan_123`).

**Fix**:
- Change `id: Mapped[int]` → `id: Mapped[str] = mapped_column(String, primary_key=True)` on `Node`, `ScanJob`, `ScanRepoStatus`, `Edge`
- Change all FK columns from `Mapped[int]` → `Mapped[str]`
- `NodeAlias.id` uses `BIGSERIAL PRIMARY KEY` per canonical DDL — this one IS an auto-increment integer
- Update the initial migration to use `sa.Text()` for all `id` columns (except `node_aliases.id`)

### E2. All JSON columns must use JSONB, not JSON
**Affects**: `phase-0-backend-scaffold.md` §7 — all models with JSON columns + §14.4 migration
**Found by**: Sonnet 4.6, GPT-5.4 (consensus)

The backend scaffold uses `from sqlalchemy import JSON` throughout. The canonical DDL uses `JSONB` everywhere.

**Fix**:
- Import `from sqlalchemy.dialects.postgresql import JSONB`
- Replace `JSON` → `JSONB` on: `Node.metadata`, `ScanJob.parameters`, `ScanJob.error_log`, `ScanRepoStatus.warnings`, `Edge.evidence`, `Edge.metadata`, `AppSetting.value`
- Update the initial migration to use `JSONB` with correct server defaults

### E3. `Edge.confidence` must be TEXT with check constraint, not NUMERIC
**Affects**: `phase-0-backend-scaffold.md` §7 (`Edge` model)
**Found by**: Sonnet 4.6

Canonical DDL: `confidence TEXT NOT NULL CHECK (confidence IN ('high', 'medium', 'low'))`.
Backend scaffold: `Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)`.

**Fix**:
```python
confidence: Mapped[str] = mapped_column(String(10), nullable=False)
# Add check constraint in __table_args__
```

### E4. Module entry points need `if __name__ == "__main__"` guards
**Affects**: `phase-0-backend-scaffold.md` §11 (main.py), §12 (worker_main.py), §13 (worker_healthcheck.py)
**Found by**: GPT-5.4

Docker compose runs `python -m archlens.worker_main` and `python -m archlens.worker_healthcheck`. Without `if __name__ == "__main__": main()` guards, these modules won't execute their main functions.

**Fix**:
- `worker_main.py`: Add `if __name__ == "__main__": main()`
- `worker_healthcheck.py`: Add `if __name__ == "__main__": main()`
- `main.py`: Compose command should use `uvicorn archlens.main:app --host 0.0.0.0 --port 8000` (already works via ASGI `app` object)

---

## High Issues (will cause incorrect behavior)

### E5. `ScanRepoStatus.__tablename__` must be `scan_repo_status` (singular)
**Affects**: `phase-0-backend-scaffold.md` §7 + §14.4
**Found by**: Sonnet 4.6, GPT-5.4 (consensus)

Canonical DDL uses `CREATE TABLE scan_repo_status`. All SQL references in the dev plan use singular form.

**Fix**: `__tablename__ = "scan_repo_status"` and rename in migration.

### E6. `ScanJob.error_log` must be JSONB array, not Text
**Affects**: `phase-0-backend-scaffold.md` §7 (`ScanJob` model)
**Found by**: Sonnet 4.6

Canonical DDL: `error_log JSONB NOT NULL DEFAULT '[]'`.
Backend scaffold: `Mapped[str | None] = mapped_column(Text, nullable=True)`.

**Fix**: `error_log: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default=sa.text("'[]'::jsonb"), nullable=False)`

### E7. `Edge.evidence` must be a JSONB array (list), not a dict
**Affects**: `phase-0-backend-scaffold.md` §7 (`Edge` model)
**Found by**: Sonnet 4.6

Canonical DDL: `evidence JSONB NOT NULL DEFAULT '[]'`.
Backend scaffold: `evidence: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)`.

**Fix**: `evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default=sa.text("'[]'::jsonb"), nullable=False)`

### E8. `AppSetting.value` must be JSONB, not Text
**Affects**: `phase-0-backend-scaffold.md` §7 (`AppSetting` model)
**Found by**: GPT-5.4

Canonical DDL: `value JSONB NOT NULL DEFAULT '{}'`.
Backend scaffold: `value: Mapped[str] = mapped_column(Text, nullable=False)`.

**Fix**: `value: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=sa.text("'{}'::jsonb"), nullable=False)`

### E9. `/health/ready` response must match canonical nested shape
**Affects**: `phase-0-backend-scaffold.md` §9 + §10
**Found by**: Sonnet 4.6, GPT-5.4 (consensus)

Canonical response has nested `checks` object with `worker.observed_at` and `worker.stale_after_seconds`. Backend scaffold has flat fields.

**Fix**: Create nested Pydantic schemas:
```python
class WorkerStatus(BaseModel):
    status: str
    observed_at: str | None = None
    stale_after_seconds: int

class HealthChecks(BaseModel):
    database: str
    worker: WorkerStatus

class HealthReadyResponse(BaseModel):
    status: str
    checks: HealthChecks
```

### E10. Dockerfile needs `PYTHONPATH` fallback
**Affects**: `phase-0-infrastructure.md` §8 (api.Dockerfile)
**Found by**: Sonnet 4.6, GPT-5.4

The editable install may fail when `src/` doesn't exist yet. Without `PYTHONPATH`, the package is un-importable.

**Fix**: Add `ENV PYTHONPATH=/app/apps/api/src` in the Dockerfile. Also create `apps/api/README.md` (referenced by pyproject.toml `readme` field).

---

## Medium Issues (should be fixed, won't block startup)

### E11. `NodeAlias` unique constraint should be `(node_id, normalized_alias)`, not `(node_id, alias)`
**Affects**: `phase-0-backend-scaffold.md` §7
**Found by**: Sonnet 4.6

**Fix**: `UniqueConstraint("node_id", "normalized_alias", name="uq_node_aliases_node_id_normalized_alias")`

### E12. Frontend and infrastructure disagree on API base URL env var
**Affects**: `phase-0-frontend-scaffold.md` + `phase-0-infrastructure.md`
**Found by**: GPT-5.4

Frontend uses `VITE_API_BASE_URL` (Vite convention). Infrastructure defines `ARCHLENS_WEB_API_BASE_URL`. Only `VITE_*` vars are exposed to browser code.

**Fix**: Remove `ARCHLENS_WEB_API_BASE_URL` from `.env.example` and Docker Compose web service. The frontend relies on same-origin `/api` proxy in both dev (Vite proxy) and prod (nginx proxy). `VITE_API_BASE_URL` is only needed for rare cases where the API is on a different origin.

### E13. `pnpm-lock.yaml` must be a Phase 0 deliverable
**Affects**: `phase-0-infrastructure.md` (Dockerfile, CI)
**Found by**: GPT-5.4

The lockfile is needed for `--frozen-lockfile` in CI and Docker builds but is never listed as a deliverable.

**Fix**: Add to Phase 0 exit criteria: `pnpm-lock.yaml` must be generated and committed after first `pnpm install`.

### E14. `.env.example` self-referencing variables don't work reliably in Docker Compose
**Affects**: `phase-0-infrastructure.md` §6 (.env.example)
**Found by**: Opus 4.6

The `.env.example` uses `${POSTGRES_PASSWORD}` inside other variables:
```
ARCHLENS_DB_URL=postgresql+asyncpg://archlens:${POSTGRES_PASSWORD}@db:5432/archlens
```
Docker Compose `.env` self-referencing variable interpolation was only added in v2.20.0 (Aug 2023). On older versions, the literal string `${POSTGRES_PASSWORD}` is passed, causing connection failures.

**Fix**: Make each URL fully literal in `.env.example` with a comment to sync passwords manually:
```dotenv
POSTGRES_PASSWORD=replace-me
# NOTE: Update the password in ALL THREE variables below
ARCHLENS_DB_URL=postgresql+asyncpg://archlens:replace-me@db:5432/archlens
ARCHLENS_MIGRATION_DB_URL=postgresql+psycopg2://archlens:replace-me@db:5432/archlens
```

### E15. Dockerfile needs source stub before `pip install` for setuptools package discovery
**Affects**: `phase-0-infrastructure.md` §8 (api.Dockerfile)
**Found by**: Opus 4.6 (more specific than E10)

The Dockerfile copies only `pyproject.toml` then runs `pip install`. But `setuptools.packages.find` needs `src/archlens/` to exist to discover the package. Modern setuptools (PEP 660 strict) creates an editable wheel with **no package mappings**.

**Fix**: Create a minimal source stub before install:
```dockerfile
COPY apps/api/pyproject.toml ./pyproject.toml
RUN mkdir -p src/archlens && touch src/archlens/__init__.py
RUN pip install --no-cache-dir -e ".[dev]"
COPY apps/api/src/ ./src/
```
Combined with E10's `ENV PYTHONPATH` as belt-and-suspenders.

---

## Summary Matrix

| Issue | Severity | Sonnet 4.6 | GPT-5.4 | Opus 4.6 | Fix Required |
|-------|----------|-----------|---------|----------|-------------|
| E1. TEXT primary keys | Critical | ✅ | ✅ | | In backend scaffold |
| E2. JSONB not JSON | Critical | ✅ | ✅ | | In backend scaffold + migration |
| E3. confidence TEXT | Critical | ✅ | | | In backend scaffold |
| E4. `__main__` guards | Critical | | ✅ | | In backend scaffold |
| E5. Table name singular | High | ✅ | ✅ | | In backend scaffold |
| E6. error_log JSONB | High | ✅ | | | In backend scaffold |
| E7. evidence as list | High | ✅ | | | In backend scaffold |
| E8. value JSONB | High | | ✅ | | In backend scaffold |
| E9. health/ready nested | High | ✅ | ✅ | ✅ | In backend scaffold |
| E10. PYTHONPATH | High | ✅ | ✅ | ✅ | In infrastructure |
| E11. UniqueConstraint | Medium | ✅ | | | In backend scaffold |
| E12. API base URL var | Medium | | ✅ | | In infra + frontend |
| E13. Lockfile deliverable | Medium | | ✅ | | In overview |
| E14. .env self-ref vars | Medium | | | ✅ | In infrastructure |
| E15. Dockerfile src stub | High | | | ✅ | In infrastructure |
