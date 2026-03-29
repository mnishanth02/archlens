# Phase 0 — Overview & Master Plan

> **Phase**: 0 (Foundation)
> **Goal**: A fully scaffolded, buildable, testable monorepo with zero business logic
> **Prerequisite**: 2-day spike completed (Section 17 of development-plan.md)

---

## 1. What Phase 0 Delivers

Phase 0 creates the entire project skeleton that all subsequent phases build upon. It is intentionally business-logic-free — every file is either configuration, scaffolding, or a placeholder.

### Deliverables

| # | Deliverable | Document |
|---|---|---|
| 1 | Monorepo root scaffolding (pnpm workspace, configs) | [Infrastructure](./phase-0-infrastructure.md) |
| 2 | `apps/api` Python/FastAPI scaffold | [Backend](./phase-0-backend-scaffold.md) |
| 3 | `apps/web` React/Vite+/shadcn scaffold | [Frontend](./phase-0-frontend-scaffold.md) |
| 4 | Canonical DDL + initial Alembic migration | [Backend §7–§14](./phase-0-backend-scaffold.md) |
| 5 | Auth + health skeleton endpoints | [Backend §10](./phase-0-backend-scaffold.md) |
| 6 | Docker Compose + Dockerfiles | [Infrastructure §5–§6](./phase-0-infrastructure.md) |
| 7 | `.env.example` | [Infrastructure §8](./phase-0-infrastructure.md) |
| 8 | README minimum setup | [Infrastructure §13](./phase-0-infrastructure.md) |
| 9 | CI skeleton (GitHub Actions) | [Infrastructure §10](./phase-0-infrastructure.md) |
| 10 | Golden test repo folder structure | [Infrastructure §11](./phase-0-infrastructure.md) |
| 11 | Empty `packages/api-client` scaffold | [Infrastructure §12](./phase-0-infrastructure.md) |

---

## 2. Exit Criteria

Phase 0 is complete when ALL of these are verified:

| # | Criterion | Verification Method |
|---|---|---|
| 1 | `docker compose up` starts `db`, `api`, `worker`, `web` | Run `docker compose up --build` and verify all 4 services are healthy |
| 2 | `alembic upgrade head` runs in API start path | Check API container logs for migration output |
| 3 | `GET /api/v1/health/live` responds `{"status": "ok"}` | `curl http://localhost:8000/api/v1/health/live` |
| 4 | `GET /api/v1/health/ready` reports DB + worker status | `curl http://localhost:8000/api/v1/health/ready` |
| 5 | Worker heartbeat row in `app_settings` | `docker compose exec db psql -U archlens -c "SELECT * FROM app_settings WHERE key='worker_heartbeat'"` |
| 6 | Web UI loads at http://localhost:3000 | Open browser, see login page |
| 7 | Auth flow works | POST token to `/api/v1/auth/token`, GET `/api/v1/auth/me` |
| 8 | README explains local startup | Read `README.md`, follow instructions on a clean checkout |
| 9 | CI pipeline passes | Push to GitHub, verify all 3 jobs pass |
| 10 | Backend tests pass | `cd apps/api && pytest` |
| 11 | Frontend builds and tests pass | `pnpm web:build && pnpm web:test` |

---

## 3. Technology Stack (Frozen for Phase 0)

> **Version check date**: 2026-03-29. Library/package baselines below were refreshed against current published releases. For the concrete Vite+ migration work, see [`upgrade-frontend-toolchain-vite-plus-1.md`](./upgrade-frontend-toolchain-vite-plus-1.md).

### Backend
| Technology | Version | Purpose |
|---|---|---|
| Python | 3.11+ | Runtime |
| FastAPI | 0.135+ | REST API framework |
| Uvicorn | 0.42+ | ASGI server |
| SQLAlchemy | 2.0.48+ (async) | ORM with asyncpg driver |
| asyncpg | 0.31+ | PostgreSQL async driver |
| psycopg2-binary | 2.9.11+ | PostgreSQL sync driver (Alembic only) |
| Alembic | 1.18+ | Database migrations |
| Pydantic | 2.12+ | Data validation & settings |
| pydantic-settings | 2.13+ | Environment configuration |
| structlog | 25.5+ | Structured JSON logging |
| cryptography | 46.x | Settings encryption (Fernet) |

### Frontend
| Technology | Version | Purpose |
|---|---|---|
| React | 19.2+ | UI framework |
| TypeScript | 6.0+ | Type safety |
| Vite+ (`vite-plus`) | 0.1.x | Preferred frontend command surface and unified local toolchain |
| Vite | 8.x | Underlying build tool & dev server used by Vite+ |
| Tailwind CSS | 4.2+ | Utility-first CSS |
| shadcn/ui | latest | Component library |
| TanStack Query | 5.95+ | Server state management |
| React Router | 7.13+ | Client-side routing |
| react-force-graph-2d | 1.29+ | Graph visualization (installed, not used until Phase 2) |
| Vitest | 4.1+ | Test framework (direct or via Vite+) |

### Infrastructure
| Technology | Version | Purpose |
|---|---|---|
| PostgreSQL | 15 | Database (metadata + graph + job queue) |
| Docker Compose | v2 | Local deployment |
| nginx | 1.27 | Static file serving + API proxy |
| pnpm | 10.x | Package manager & workspace |
| GitHub Actions | v4 | CI/CD |

---

## 4. Parallel Work Streams

Phase 0 is designed for 3 parallel work streams that can be executed by independent AI agents:

### Stream A: Root Tooling + Frontend Scaffold
**Input**: None (can start immediately)
**Output**: Working React app with auth, routing, layout, and placeholder pages

Files created:
- `pnpm-workspace.yaml`
- `package.json` (root)
- `tsconfig.base.json`
- `apps/web/**` (entire frontend scaffold)
- `packages/api-client/**` (empty scaffold)

### Stream B: Python Backend Scaffold
**Input**: None (can start immediately)
**Output**: Working FastAPI app with health endpoints, DB models, worker heartbeat

Files created:
- `apps/api/pyproject.toml`
- `apps/api/alembic.ini`
- `apps/api/pytest.ini`
- `apps/api/src/archlens/**` (entire backend scaffold)
- `apps/api/tests/**` (test scaffold)

### Stream C: Infrastructure
**Input**: Depends on Stream A (`package.json`) and Stream B (`pyproject.toml`)
**Output**: Working Docker Compose stack, CI pipeline, documentation

Files created:
- `docker-compose.yml`
- `infra/docker/api.Dockerfile`
- `infra/docker/web.Dockerfile`
- `infra/docker/nginx.conf`
- `.github/workflows/ci.yml`
- `.env.example`
- `.gitignore`
- `README.md`
- `testdata/golden-repos/**`

### Dependency Graph

```
Stream A ──────────────────────┐
  (frontend scaffold)          │
                               ├──→ Stream C ──→ Integration Test
Stream B ──────────────────────┤    (infra)      (docker compose up)
  (backend scaffold)           │
                               │
Note: A & B have NO dependency │
on each other — fully parallel │
```

---

## 5. File Inventory

### Total files to create: ~70+

**Root (8 files)**:
- `package.json`, `pnpm-workspace.yaml`, `tsconfig.base.json`, `eslint.config.mjs`
- `docker-compose.yml`, `.env.example`, `.gitignore`, `README.md`

**Backend (~25 files)**:
- `apps/api/pyproject.toml`, `alembic.ini`, `pytest.ini`
- `src/archlens/`: `__init__.py`, `main.py`, `worker_main.py`, `worker_healthcheck.py`
- `src/archlens/api/`: `__init__.py`, `routes/__init__.py`, `routes/health.py`
- `src/archlens/core/`: `__init__.py`, `config.py`, `db.py`, `logging.py`, `security.py`
- `src/archlens/db/`: `__init__.py`, `models.py`, `repositories.py`
- `src/archlens/db/migrations/`: `env.py`, `script.py.mako`, `versions/202603290001_initial_schema.py`
- `src/archlens/schemas/`: `__init__.py`, `common.py`
- `src/archlens/services/`: `__init__.py`, `analysis/__init__.py`
- `tests/`: `__init__.py`, `conftest.py`, `unit/__init__.py`, `integration/__init__.py`, `api/__init__.py`, `golden/__init__.py`

**Frontend (~30+ files)**:
- Config: `package.json`, `tsconfig.json`, `tsconfig.app.json`, `tsconfig.node.json`, `vite.config.ts`, `vitest.config.ts`, `eslint.config.mjs`, `components.json`
- Source: `index.html`, `src/main.tsx`, `src/index.css`, `src/vite-env.d.ts`
- App: `src/app/App.tsx`, `router.tsx`, `providers.tsx`
- Features: `src/features/auth/AuthGate.tsx`, `LoginPage.tsx`, `useAuth.ts`
- Components: `src/components/layout/AppLayout.tsx`, `AppSidebar.tsx`, `AppBreadcrumb.tsx`
- Pages: `src/pages/scans/index.tsx`, `graph/index.tsx`, `settings/index.tsx`
- Lib: `src/lib/api.ts`, `query-client.ts`, `utils.ts`
- Types: `src/types/index.ts`
- Tests: `src/__tests__/App.test.tsx`, test setup file

**Infrastructure (~15 files)**:
- `infra/docker/api.Dockerfile`, `web.Dockerfile`, `nginx.conf`
- `.github/workflows/ci.yml`
- `packages/api-client/`: `package.json`, `tsconfig.json`, `src/index.ts`, `README.md`
- `testdata/golden-repos/*/README.md` (9 files)

---

## 6. Conventions & Rules

### From the Development Plan (non-negotiable)

1. **Backend routes are capped at 5 files**: `health.py`, `settings.py`, `bitbucket.py`, `scans.py`, `graph.py`
2. **One analysis pipeline file**: `services/analysis/pipeline.py` (Phase 1)
3. **pnpm workspace is intentionally small**: only `apps/web` and `packages/api-client`
4. **No Neo4j, no Redis, no Celery**: PostgreSQL only
5. **No framer-motion**: Tailwind transitions + Radix data-state only
6. **Codegen in Phase 3**: handwritten API client until then
7. **`curated_by` from auth token**: never from request bodies
8. **Fail-fast on invalid config**: app must crash on startup if required env vars are missing/placeholder

### Naming Conventions
- **Python**: `snake_case` for files, modules, functions, variables
- **TypeScript**: `PascalCase` for components/types, `camelCase` for functions/variables, `kebab-case` for file names (except components which use `PascalCase`)
- **SQL**: `snake_case` for tables and columns
- **Docker**: service names match code naming (`api`, `worker`, `web`, `db`)
- **Env vars**: `ARCHLENS_` prefix, `UPPER_SNAKE_CASE`

### Migration Naming
- Format: `YYYYMMDDHHMM_short_description.py`
- Example: `202603290001_initial_schema.py`

---

## 7. Risk Mitigations for Phase 0

| Risk | Mitigation |
|---|---|
| Docker build fails due to missing context | Build context is repo root (`.`), verified in CI |
| pnpm workspace resolution errors | All workspace packages have `package.json` before first `pnpm install` |
| Alembic uses wrong database URL | Separate env vars: `ARCHLENS_DB_URL` (async) vs `ARCHLENS_MIGRATION_DB_URL` (sync) |
| CI fails on first run (no lockfile) | Initial `pnpm install` without `--frozen-lockfile`, then commit lockfile |
| Settings encryption key format | Document how to generate valid Fernet key in README |
| Worker heartbeat check fails early | `start_period` in Docker healthcheck gives services time to initialize |

---

## 8. What Phase 0 Does NOT Include

These are explicitly deferred — do not implement:

- ❌ Bitbucket connector or any SCM logic
- ❌ Scan creation/execution
- ❌ Analysis pipeline code
- ❌ Graph query endpoints
- ❌ Settings endpoints (beyond health)
- ❌ Frontend API integration (beyond auth)
- ❌ SSE streaming
- ❌ Export functionality
- ❌ Any real data processing
- ❌ APScheduler integration (installed but not wired)
- ❌ detect-secrets integration (installed but not used)

Phase 0 proves the skeleton works. Phase 1 fills it with backend logic. Phase 2 fills it with frontend.
