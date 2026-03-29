# ArchLens Development Plan

> This document is the reconciled, production-ready single source of truth for the ArchLens MVP. It supersedes `docs/implementation-plan.md`, the GPT-generated plan, and both review documents.

## 1. Overview

ArchLens is an internal architecture discovery platform for migration planning. It connects to Bitbucket Data Center, scans selected repositories, detects deployable services and their dependencies, stores an explainable graph in PostgreSQL, and lets architects review, confirm, reject, search, and export the resulting topology.

### Team context

- Team size: 2-3 developers, accelerated by AI coding agents
- Deployment model: single-tenant internal tool on company-managed infrastructure
- Primary users: architects and engineering leads
- Scale target: 200-500 repositories, scanned in batches
- MVP outcome: a working internal demo against real Bitbucket Data Center repositories

### Non-negotiable implementation decisions

1. **One analysis pipeline file**: `apps/api/src/archlens/services/analysis/pipeline.py` contains `analyze_repo()` and its private helpers.
2. **Backend routes are capped at 5 files**:
   - `health.py` (health + auth)
   - `settings.py`
   - `bitbucket.py`
   - `scans.py`
   - `graph.py` (graph + nodes + edges + export)
3. **Monorepo is intentionally small**: pnpm workspace contains only `apps/web` and `packages/api-client`. `apps/api` is co-located but managed by Python tooling.
4. **Frontend stays in one app**: shared app types live in `apps/web/src/types/`; shared UI components live in `apps/web/src/components/`.
5. **Runtime split**: Docker Compose runs `api`, `worker`, `web`, and `db`. `api` and `worker` reuse the same Python codebase/image, but only the worker mounts the repo working volume.
6. **Database**: PostgreSQL is the canonical graph store, job queue, and settings store. No Neo4j, no Redis, no Celery for MVP.
7. **SCM support**: Bitbucket Data Center only for MVP, but all Bitbucket logic sits behind an `SCMConnector` abstraction.
8. **Secrets first**: `detect-secrets` is a required gating step before config/IaC parsing. Files with detected secrets are skipped, warned, and recorded per repo; the repo scan continues.
9. **Graph UX**: search-first and service-centric; no default mega-graph. `react-force-graph` interactions are callback-driven and all detail panels are state-driven.
10. **Animations**: no `framer-motion`. Use Tailwind transitions and shadcn/Radix animation utilities only.
11. **Scheduled polling**: implemented in the worker via APScheduler using `ARCHLENS_SCAN_SCHEDULE_CRON`; disabled by default and persisted in `app_settings`.
12. **Manual curation identity**: `curated_by` always comes from the authenticated token subject, never from request bodies.
13. **Codegen choice**: use `openapi-typescript` + `openapi-fetch`, introduced in Phase 3 after API stabilization.

### MVP scope summary

In MVP, ArchLens must support:
- Bitbucket PAT-based connectivity and repository selection
- project-wide scans and explicit repo selection
- default-branch scanning with optional per-scan branch override
- Spring Boot service and dependency detection
- AWS resource inventory stub via lightweight `CloudResource` detection + manual entry support
- scan management, retry within the same scan, SSE progress, manual edge curation, and CSV/JSON export

Out of scope for MVP:
- full Terraform/CloudFormation parsing
- shared config repo resolution
- multi-SCM production support
- SSO / Entra ID
- multi-language deep analyzers
- migration wave planning and Azure mapping intelligence

---

## 2. Monorepo Structure

### Canonical directory layout (simplified)

```text
archlens/
├─ apps/
│  ├─ api/
│  │  ├─ src/archlens/
│  │  │  ├─ api/routes/
│  │  │  │  ├─ health.py              # /health/* + /auth/*
│  │  │  │  ├─ settings.py            # /settings/*
│  │  │  │  ├─ bitbucket.py           # /bitbucket/*
│  │  │  │  ├─ scans.py               # /scans/* + SSE
│  │  │  │  └─ graph.py               # /graph, /nodes, /edges, /export
│  │  │  ├─ core/
│  │  │  │  ├─ config.py
│  │  │  │  ├─ db.py
│  │  │  │  ├─ logging.py
│  │  │  │  └─ security.py
│  │  │  ├─ db/
│  │  │  │  ├─ models.py
│  │  │  │  ├─ repositories.py
│  │  │  │  └─ migrations/
│  │  │  ├─ schemas/
│  │  │  │  ├─ common.py
│  │  │  │  ├─ settings.py
│  │  │  │  ├─ scans.py
│  │  │  │  └─ graph.py
│  │  │  ├─ services/
│  │  │  │  ├─ scm.py                 # SCMConnector ABC + DTOs
│  │  │  │  ├─ bitbucket.py           # BitbucketDCConnector
│  │  │  │  ├─ scanning.py            # scan orchestration + queue ops + scheduler config
│  │  │  │  ├─ worker.py              # worker loop + heartbeat + stale requeue
│  │  │  │  ├─ graph.py               # query, upsert, export, curation
│  │  │  │  ├─ sse.py                 # in-process event fanout
│  │  │  │  └─ analysis/
│  │  │  │     └─ pipeline.py         # analyze_repo() + private helpers only
│  │  │  ├─ main.py
│  │  │  ├─ worker_main.py
│  │  │  └─ worker_healthcheck.py   # healthcheck script for Docker
│  │  ├─ tests/
│  │  │  ├─ unit/
│  │  │  ├─ integration/
│  │  │  ├─ api/
│  │  │  └─ golden/
│  │  ├─ pyproject.toml
│  │  ├─ alembic.ini
│  │  └─ pytest.ini
│  └─ web/
│     ├─ src/
│     │  ├─ app/
│     │  ├─ pages/
│     │  │  ├─ scans/
│     │  │  ├─ graph/
│     │  │  └─ settings/
│     │  ├─ components/
│     │  │  ├─ layout/
│     │  │  ├─ scans/
│     │  │  ├─ graph/
│     │  │  ├─ panels/
│     │  │  └─ common/
│     │  ├─ features/
│     │  │  ├─ scans/
│     │  │  ├─ graph/
│     │  │  ├─ edges/
│     │  │  ├─ settings/
│     │  │  └─ auth/
│     │  ├─ lib/
│     │  │  ├─ api.ts                 # handwritten until Phase 3
│     │  │  ├─ query-client.ts
│     │  │  └─ graph-transform.ts
│     │  ├─ types/
│     │  └─ main.tsx
│     ├─ components.json
│     ├─ package.json
│     ├─ tsconfig.json
│     ├─ vite.config.ts
│     └─ vitest.config.ts
├─ packages/
│  └─ api-client/                     # generated in Phase 3 from OpenAPI
├─ testdata/
│  └─ golden-repos/
├─ infra/
│  └─ docker/
├─ .github/workflows/
├─ package.json
├─ pnpm-workspace.yaml
├─ tsconfig.base.json
├─ eslint.config.mjs
├─ docker-compose.yml
├─ .env.example
└─ README.md
```

### pnpm workspace config

```yaml
packages:
  - "apps/web"
  - "packages/api-client"
```

### Root configuration rules

- `apps/api` is **not** a pnpm workspace package.
- Root `package.json` provides orchestration scripts only (`web:dev`, `web:test`, `api:dev`, `compose:up`, `codegen:client`).
- Root TypeScript and ESLint configs are shared from the root; there are no config packages.
- `packages/api-client` is created in Phase 0 as an empty package scaffold and populated in Phase 3 when the OpenAPI contract stabilizes.
- `apps/web/src/lib/api.ts` is the source of truth for frontend API access until codegen replaces it.

---

## 3. Database Schema

### Canonical schema principles

- Start from the finalized plan's Section 5 DDL.
- Apply the required additive changes for edge uniqueness, scan provenance, curation fields, `scan_jobs.name`, and `app_settings`.
- Extend the node and edge type lists only where required to satisfy explicit MVP scope: `CloudResource` nodes and `USES_CLOUD_RESOURCE` edges.
- Keep the column name `confidence` everywhere.
- `evidence` is an array of evidence objects, replacing the old single `evidence_detail` object.
- Confirmed/rejected edges survive rescans; rescans only update evidence and scan provenance.

### Canonical IDs

- Repository: `repo:<project_key>/<repo_slug>`
- Service: `svc:<canonical-service-name>`
- Database: `db:<normalized-name>`
- Topic: `topic:<normalized-name>`
- External system: `ext:<normalized-name>`
- Cloud resource: `cloud:<provider>:<resource-type>:<normalized-name>`

### Service name normalization

1. Canonical name = `spring.application.name`, lowercased, if present.
2. Fallback = deployable module name; second fallback = repo slug.
3. Matching aliases are generated by lowercasing, replacing `_` and `.` with `-`, and storing stripped variants with `-service` / `-api` removed.
4. `nodes.name` stores the canonical name; aliases are stored in `node_aliases`.
5. Matching logic uses aliases, but persisted service IDs keep the canonical full name.

### Canonical DDL

```sql
CREATE TABLE nodes (
    id          TEXT PRIMARY KEY,
    type        TEXT NOT NULL CHECK (type IN (
                    'Repository',
                    'Service',
                    'Database',
                    'Topic',
                    'ExternalSystem',
                    'CloudResource'
                )),
    name        TEXT NOT NULL,
    repo_id     TEXT REFERENCES nodes(id),
    metadata    JSONB NOT NULL DEFAULT '{}',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE node_aliases (
    id               BIGSERIAL PRIMARY KEY,
    node_id          TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    alias            TEXT NOT NULL,
    normalized_alias TEXT NOT NULL,
    source           TEXT NOT NULL CHECK (source IN (
                        'canonical',
                        'config',
                        'repo',
                        'module',
                        'match-rule',
                        'manual'
                    )),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (node_id, normalized_alias)
);

CREATE TABLE scan_jobs (
    id          TEXT PRIMARY KEY,
    name        TEXT,
    status      TEXT NOT NULL DEFAULT 'queued' CHECK (status IN (
                    'queued',
                    'running',
                    'succeeded',
                    'failed',
                    'partial'
                )),
    trigger_type TEXT NOT NULL DEFAULT 'manual' CHECK (trigger_type IN ('manual', 'scheduled', 'retry')),
    parameters  JSONB NOT NULL DEFAULT '{}',
    total_repos INTEGER NOT NULL DEFAULT 0,
    scanned     INTEGER NOT NULL DEFAULT 0,
    failed      INTEGER NOT NULL DEFAULT 0,
    error_log   JSONB NOT NULL DEFAULT '[]',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE scan_repo_status (
    id           TEXT PRIMARY KEY,
    scan_job_id  TEXT NOT NULL REFERENCES scan_jobs(id) ON DELETE CASCADE,
    repo_id      TEXT NOT NULL,
    project_key  TEXT NOT NULL,
    repo_slug    TEXT NOT NULL,
    repo_name    TEXT NOT NULL,
    branch       TEXT,
    status       TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'succeeded', 'failed')),
    error_msg    TEXT,
    warnings     JSONB NOT NULL DEFAULT '[]',
    retries      INTEGER NOT NULL DEFAULT 0 CHECK (retries >= 0 AND retries <= 3),
    started_at   TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (scan_job_id, project_key, repo_slug)
);

CREATE TABLE edges (
    id                 TEXT PRIMARY KEY,
    source_id          TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    target_id          TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    type               TEXT NOT NULL CHECK (type IN (
                           'CONTAINS',
                           'CALLS',
                           'USES_DB',
                           'PUBLISHES_TO',
                           'CONSUMES_FROM',
                           'USES_CLOUD_RESOURCE'
                       )),
    confidence         TEXT NOT NULL CHECK (confidence IN ('high', 'medium', 'low')),
    evidence           JSONB NOT NULL DEFAULT '[]',
    status             TEXT NOT NULL DEFAULT 'discovered' CHECK (status IN ('discovered', 'confirmed', 'rejected')),
    first_seen_scan_id TEXT REFERENCES scan_jobs(id),
    last_seen_scan_id  TEXT REFERENCES scan_jobs(id),
    curation_note      TEXT,
    curated_by         TEXT,
    curated_at         TIMESTAMPTZ,
    metadata           JSONB NOT NULL DEFAULT '{}',
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (source_id, target_id, type)
);

CREATE TABLE app_settings (
    key          TEXT PRIMARY KEY,
    value        JSONB NOT NULL DEFAULT '{}',
    is_encrypted BOOLEAN NOT NULL DEFAULT FALSE,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_nodes_type ON nodes(type);
CREATE INDEX idx_nodes_repo_id ON nodes(repo_id);
CREATE INDEX idx_nodes_name_lower ON nodes ((lower(name)));
CREATE INDEX idx_node_aliases_normalized_alias ON node_aliases(normalized_alias);
CREATE INDEX idx_edges_source ON edges(source_id);
CREATE INDEX idx_edges_target ON edges(target_id);
CREATE INDEX idx_edges_status ON edges(status);
CREATE INDEX idx_edges_type ON edges(type);
CREATE INDEX idx_edges_confidence ON edges(confidence);
CREATE INDEX idx_scan_jobs_status ON scan_jobs(status);
CREATE INDEX idx_scan_repo_status_job ON scan_repo_status(scan_job_id);
CREATE INDEX idx_scan_repo_status_status ON scan_repo_status(status);
-- Note: app_settings.key is PRIMARY KEY, no additional index needed
```

### Evidence object shape

```json
{
  "kind": "config",
  "file": "src/main/resources/application.yml",
  "locator": "clients.customer.base-url",
  "detail": "Resolved service alias customer-service",
  "source_scan_id": "scan_2026_03_29_001",
  "confidence": "high"
}
```

### `app_settings` keys used in MVP

- `bitbucket_config` → encrypted PAT + base URL + username + SSL flag + allowlists
- `scan_schedule` → cron expression + enabled flag + scope source
- `worker_heartbeat` → worker id + observed_at + current activity summary

### Edge behavior rules

- Upsert key: `(source_id, target_id, type)`
- First discovery sets both `first_seen_scan_id` and `last_seen_scan_id`
- Subsequent rescans update only `last_seen_scan_id`, merge new evidence, and preserve any existing `status`, `curation_note`, `curated_by`, and `curated_at`
- Manual curation never deletes an edge; rejected edges remain queryable and exportable when explicitly requested

### Confidence combination rules

- Any High evidence on an edge → edge confidence becomes `high`
- Multiple agreeing Medium evidence items → promote to `high`
- Only Low evidence → remains `low`

---

## 4. Module Breakdown

### Backend modules (lean by design)

| Module | Responsibility | Key files |
|---|---|---|
| API route layer | HTTP surface for health/auth, settings, Bitbucket, scans, graph/nodes/edges/export | `api/routes/health.py`, `settings.py`, `bitbucket.py`, `scans.py`, `graph.py` |
| Core | app settings, DB sessions, auth token validation, logging | `core/config.py`, `db.py`, `security.py`, `logging.py` |
| DB | SQLAlchemy models, migration scripts, repository helpers | `db/models.py`, `db/repositories.py`, `db/migrations/*` |
| SCM abstraction | stable connector interface and shared DTOs | `services/scm.py` |
| Bitbucket connector | Bitbucket DC auth, pagination, repo enumeration, shallow clone | `services/bitbucket.py` |
| Scan orchestration | create scans, enumerate repos, stale-job recovery, retry logic, scheduler wiring | `services/scanning.py` |
| Worker | worker loop, job locking, heartbeat, schedule execution, cleanup | `services/worker.py`, `worker_main.py` |
| SSE fanout | in-process scan progress broadcaster | `services/sse.py` |
| Analysis pipeline | one-file analysis pipeline with private helpers | `services/analysis/pipeline.py` |
| Graph service | node/edge upsert, curation, graph queries, exports | `services/graph.py` |
| Schemas | Pydantic request/response models | `schemas/common.py`, `settings.py`, `scans.py`, `graph.py` |

### Frontend modules

| Module | Responsibility | Key files |
|---|---|---|
| App shell | router, auth gate, query client, page layout | `src/app/*`, `src/components/layout/*` |
| Scan management | scan creation, scan list, repo progress, retry, SSE subscription | `src/pages/scans/*`, `src/features/scans/*` |
| Graph explorer | graph fetch, graph transform, filters, search, expansion | `src/pages/graph/*`, `src/features/graph/*` |
| Edge curation | edge detail panel, confirm/reject workflow, evidence rendering | `src/features/edges/*`, `src/components/panels/*` |
| Settings | Bitbucket configuration, connection test, schedule visibility | `src/pages/settings/*`, `src/features/settings/*` |
| Shared UI | tables, badges, empty states, shell elements, graph legends | `src/components/common/*`, `src/components/scans/*`, `src/components/graph/*` |
| Frontend types | view models and UI-only types | `src/types/*` |

### SCM connector interface

```python
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

@dataclass
class Project:
    id: str
    key: str
    name: str
    description: str | None

@dataclass
class Repo:
    id: str
    project_key: str
    slug: str
    name: str
    clone_url: str
    default_branch: str

class SCMConnector(ABC):
    @abstractmethod
    async def authenticate(self, credentials: dict) -> bool: ...

    @abstractmethod
    async def list_projects(self, page: int, page_size: int) -> tuple[list[Project], int]: ...

    @abstractmethod
    async def list_repos(self, project_key: str, page: int, page_size: int) -> tuple[list[Repo], int]: ...

    @abstractmethod
    async def clone_repo(self, repo: Repo, dest_path: Path, branch: str | None = None, shallow: bool = True) -> Path: ...
```

### Analysis pipeline file contents

`services/analysis/pipeline.py` contains:
- public entrypoint: `analyze_repo(...)`
- private helpers only, such as:
  - `_classify_repo()`
  - `_detect_modules()`
  - `_extract_code_dependencies()`
  - `_scrub_secrets()`
  - `_parse_config_files()`
  - `_detect_cloud_resources()`
  - `_merge_evidence()`
  - `_apply_confidence_rules()`
  - `_persist_graph_results()`
  - `_apply_optional_ai_summary()`

No additional analysis files are permitted in MVP.

---

## 5. Implementation Phases

> The mandatory 2-day spike happens **before Phase 0** and is defined in Section 17.

### Phase 0 - Foundation

**Entry criteria**
- Spike completed and assumptions validated
- stack choices frozen
- repo available for initial scaffolding

**Build**
- monorepo/root scaffolding
- `apps/api` + `apps/web` bootstrap
- canonical DDL + initial Alembic migration
- auth + health skeleton
- Docker Compose + Dockerfiles
- `.env.example`
- README minimum setup
- CI skeleton
- golden test repo folder structure
- empty `packages/api-client` package scaffold only

**Parallel work inside the phase**
- AI task A: root tooling + pnpm workspace + web scaffold
- AI task B: Python app scaffold + Alembic + canonical models
- AI task C: compose, Dockerfiles, CI, README, `.env.example`

**Exit criteria**
- `docker compose up` starts `db`, `api`, `worker`, and `web`
- `alembic upgrade head` runs automatically in the API start path
- `/api/v1/health/live` and `/api/v1/health/ready` respond
- worker heartbeat row is written to `app_settings`
- README explains local startup, migrations, tests, and first scan flow

### Phase 1 - Backend core

**Entry criteria**
- Phase 0 complete
- canonical schema and route boundaries stable

**Build**
- `SCMConnector` ABC and `BitbucketDCConnector`
- Bitbucket settings and connection test flow
- project/repo listing APIs
- scan creation/list/detail/retry APIs
- worker queue loop with stale-job recovery
- APScheduler wiring and schedule persistence
- one-file analysis pipeline with secret scrubbing
- graph upsert/query/export services
- SSE scan progress endpoint
- worker heartbeat and readiness checks

**Parallel work inside the phase**
- AI task A: Bitbucket connector + settings endpoints
- AI task B: scan orchestration + worker + heartbeat + scheduler
- AI task C: graph persistence + graph/export query service
- AI task D: one-file analysis pipeline + golden tests

**Exit criteria**
- a real scan can be created from the API
- worker clones repos, analyzes them, and persists nodes/edges
- failed repos can be retried within the same scan ID
- secret-bearing files are skipped and warnings appear in `scan_repo_status`
- scan progress streams over SSE
- golden backend integration tests pass

### Phase 2 - Frontend core

**Entry criteria**
- core backend endpoints working against golden repos
- scan and graph contracts stable enough for UI integration

**Build**
- token entry/auth gate
- settings page with masked Bitbucket config
- scan management page with create dialog and retry flow
- live scan progress via SSE
- graph explorer shell with search, filters, and expand-on-demand
- node and edge detail panels
- curation flow and export modal

**Parallel work inside the phase**
- AI task A: app shell + auth + settings page
- AI task B: scan management + progress table + SSE client
- AI task C: graph canvas + filters + legends
- AI task D: detail panels + curation + export UX

**Exit criteria**
- user can save/test Bitbucket settings
- user can create project-wide or repo-specific scans
- user can watch progress live, inspect graph results, and confirm/reject edges
- export works from the UI for current graph filters

### Phase 3 - Integration and contracts

**Entry criteria**
- backend and frontend functional independently
- API shapes stable after initial end-to-end validation

**Build**
- emit OpenAPI from FastAPI
- generate `packages/api-client` using `openapi-typescript` + `openapi-fetch`
- replace handwritten frontend API wrappers incrementally
- add contract drift checks in CI
- tighten pagination, filtering, and error handling
- performance tuning for graph payload size and graph load time
- verify edge preservation and rescan semantics end-to-end

**Parallel work inside the phase**
- AI task A: OpenAPI cleanup + client generation scripts
- AI task B: frontend migration to generated client
- AI task C: contract tests + CI drift check
- AI task D: performance tuning + export validation

**Exit criteria**
- generated client is used for stable endpoints
- CI fails on OpenAPI/client drift
- graph explorer loads pilot graph within target budget
- rescan behavior preserves manual curation and appends evidence correctly

### Phase 4 - Production readiness

**Entry criteria**
- end-to-end MVP workflow proven against real repos

**Build**
- observability hardening
- security review and secret-handling verification
- compose production overrides and deployment notes
- backup/restore and operational runbooks
- final success-criteria validation

**Parallel work inside the phase**
- AI task A: health, logs, operational diagnostics
- AI task B: security and settings-encryption validation
- AI task C: CI hardening, coverage, golden repo expansion
- AI task D: documentation and runbooks

**Exit criteria**
- success criteria in Section 14 are met or explicitly assessed
- compose deployment is reproducible
- docs are complete enough for handoff to a new developer or AI agent

---

## 6. Work Streams

### Stream 1 - Backend

**Owns**
- `apps/api/src/archlens/**`
- `apps/api/tests/**`

**Sub-tasks**
1. canonical models + Alembic migration
2. route skeletons and schema models
3. `SCMConnector` + `BitbucketDCConnector`
4. scan job orchestration + retry + stale-job recovery
5. worker loop + heartbeat + APScheduler
6. single-file analysis pipeline
7. graph query, curation, export logic
8. SSE progress broker

**Parallelizable by AI agents**
- DB/migrations and route DTOs can proceed in parallel
- connector work can proceed in parallel with graph query work
- worker orchestration can proceed in parallel with analysis golden tests once schema contracts are fixed
- analysis private-helper implementation can be parallelized internally, but all final code merges into `pipeline.py`

**File ownership boundaries**
- only one agent edits `db/models.py` and the initial migration at a time
- only one agent edits `services/analysis/pipeline.py` at a time
- route file ownership can split by file: `health.py`, `settings.py`, `bitbucket.py`, `scans.py`, `graph.py`

### Stream 2 - Frontend

**Owns**
- `apps/web/**`

**Sub-tasks**
1. app shell and auth gate
2. settings page and forms
3. scan dashboard, create-scan dialog, retry flow
4. SSE subscription and progress visualization
5. graph explorer canvas and filter state
6. node/edge detail panels
7. export modal and download handling

**Parallelizable by AI agents**
- settings/auth can proceed independently of graph work
- scan dashboard can proceed in parallel with graph canvas after API mocks exist
- detail panels and export modal can proceed in parallel once entity shapes are agreed

**File ownership boundaries**
- shell/router files owned by one agent
- graph page + graph components owned by one agent
- scan page + scan components owned by one agent
- shared component primitives only edited after consumers are identified

### Stream 3 - Infrastructure

**Owns**
- `docker-compose.yml`
- `infra/docker/**`
- `.github/workflows/**`
- `testdata/golden-repos/**`
- `packages/api-client/**` (Phase 3 onward)
- root docs/config (`README.md`, `.env.example`, root scripts)

**Sub-tasks**
1. compose and Dockerfiles
2. migration startup wiring
3. CI jobs for Python + web + codegen drift
4. golden repo fixtures
5. contract packaging and client generation
6. local-dev and production deployment docs

**Parallelizable by AI agents**
- golden repo fixture authoring can run in parallel with CI setup
- compose and Dockerfiles can run in parallel with README and `.env.example`
- API client codegen begins only in Phase 3 after backend contract stabilization

**File ownership boundaries**
- one agent owns `docker-compose.yml`
- one agent owns GitHub Actions workflow files
- golden repo fixture directories can be split by fixture
- `packages/api-client` is isolated from `apps/web` until adoption PRs

---

## 7. Feature Implementation Details

### 7.1 Authentication and health

- **Modules involved**: `core/security.py`, `api/routes/health.py`, `schemas/common.py`
- **API endpoints**:
  - `POST /api/v1/auth/token`
  - `GET /api/v1/auth/me`
  - `GET /api/v1/health/live`
  - `GET /api/v1/health/ready`
- **DB operations**:
  - read `app_settings.worker_heartbeat` for readiness
  - no auth user table in MVP
- **UI components**: `Card`, `Input`, `Button`, `Alert`, `Badge`
- **Key implementation notes**:
  - shared app token is validated server-side; subject resolves to `mvp-admin` unless later replaced by JWT `sub`
  - `curated_by` always uses the resolved subject from the auth dependency
  - `/health/live` checks process liveness only
  - `/health/ready` checks DB connectivity and worker heartbeat freshness
- **Dependencies**: Phase 0 only

### 7.2 Bitbucket settings and repository catalog

- **Modules involved**: `api/routes/settings.py`, `api/routes/bitbucket.py`, `services/scm.py`, `services/bitbucket.py`
- **API endpoints**:
  - `GET /api/v1/settings/bitbucket`
  - `PUT /api/v1/settings/bitbucket`
  - `POST /api/v1/settings/bitbucket/test`
  - `GET /api/v1/bitbucket/projects`
  - `GET /api/v1/bitbucket/projects/{project_key}/repos`
- **DB operations**:
  - upsert `app_settings.key='bitbucket_config'`
  - upsert `app_settings.key='scan_schedule'`
- **UI components**: `Form`, `Input`, `PasswordInput`, `Switch`, `Button`, `Card`, `Table`, `Alert`
- **Key implementation notes**:
  - credentials are bootstrapped from env vars on first startup if DB settings do not exist
  - PAT is stored encrypted before persisting to `app_settings`
  - GET returns masked values only (`pat_configured: true/false`)
  - `scan_schedule_cron` lives in the settings payload; blank/null disables scheduling
  - Bitbucket pagination is passed through cleanly to the UI
- **Dependencies**: auth, encryption config, connector

### 7.3 Scan orchestration, retry, scheduler, and SSE

- **Modules involved**: `api/routes/scans.py`, `services/scanning.py`, `services/worker.py`, `services/sse.py`
- **API endpoints**:
  - `POST /api/v1/scans`
  - `GET /api/v1/scans`
  - `GET /api/v1/scans/{id}`
  - `GET /api/v1/scans/{id}/repos`
  - `POST /api/v1/scans/{id}/retry`
  - `GET /api/v1/scans/{id}/events`
- **DB operations**:
  - insert `scan_jobs`
  - insert `scan_repo_status` rows for all selected repos
  - on startup requeue stale running rows older than 10 minutes in both `scan_jobs` and `scan_repo_status`
  - update `app_settings.worker_heartbeat` every 60 seconds
- **UI components**: `DataTable`, `Badge`, `Progress`, `Dialog`, `Tabs`, `Button`, `Skeleton`
- **Key implementation notes**:
  - project-wide and repo-specific selections are both supported in the scan create payload
  - branch defaults to repo default branch; optional override applies to all repos in the scan
  - retry requeues only failed repos within the same scan ID and sets `trigger_type='retry'`
  - worker uses DB locking with `FOR UPDATE SKIP LOCKED`
  - scheduled scans are created by APScheduler in the worker using the persisted cron and current Bitbucket allowlist scope
  - SSE emits `scan.updated`, `repo.updated`, `heartbeat`, `scan.completed`, and `scan.failed`
- **Dependencies**: Bitbucket settings, worker, backend DB

### 7.4 Analysis pipeline

- **Modules involved**: `services/analysis/pipeline.py`, `services/worker.py`, `services/graph.py`
- **API endpoints**: invoked indirectly by scan execution
- **DB operations**:
  - upsert repository and service nodes
  - upsert alias rows
  - upsert edges and append new evidence
  - write warnings/errors to `scan_repo_status`
- **UI components**: warning badges in repo status table, evidence accordion in edge detail panel
- **Key implementation notes**:
  - order inside `analyze_repo()`:
    1. classify repo/framework
    2. detect modules
    3. extract code-level dependencies
    4. `scrub_secrets(repo_path)` over config/IaC candidates
    5. parse only non-flagged config files
    6. run basic `CloudResource` detection stub
    7. merge evidence and apply confidence rules
    8. persist nodes/edges
    9. optionally attach AI service summary metadata
  - if secrets are detected in a file:
    - log a warning
    - skip that file only
    - add a warning record to `scan_repo_status.warnings`
    - continue the repo scan
  - service naming uses canonical name + alias table
  - confidence rules are deterministic, not learned
  - rescan behavior preserves manual edge state and notes
- **Dependencies**: Bitbucket clone, graph persistence

### 7.5 Cloud resource inventory stub

- **Modules involved**: `services/analysis/pipeline.py`, `services/graph.py`, `api/routes/graph.py`
- **API endpoints**:
  - surfaced through `GET /api/v1/graph`, `GET /api/v1/nodes`, `GET /api/v1/nodes/{id}`
- **DB operations**:
  - create `CloudResource` nodes only for AWS resources that do not already map naturally to `Database` or `Topic`
  - create `USES_CLOUD_RESOURCE` edges from services to cloud resources
- **UI components**: graph legends, node detail panel, export
- **Key implementation notes**:
  - MVP stub sources:
    - known config patterns (for example S3 bucket names, Lambda ARNs, API Gateway URLs)
    - basic filename detection for `template.yaml`, `cloudformation*.yml`, `*.tf` to seed a low-confidence placeholder
    - manual entry support through DB seeding or admin script, not a dedicated UI in MVP
  - do **not** implement full IaC parsing in MVP
  - if a resource is clearly a database or messaging endpoint, prefer `Database` or `Topic` over `CloudResource`
- **Dependencies**: analysis pipeline, graph model, export

### 7.6 Graph explorer and search

- **Modules involved**: `api/routes/graph.py`, `services/graph.py`, `apps/web/src/features/graph/*`
- **API endpoints**:
  - `GET /api/v1/graph`
  - `GET /api/v1/nodes?q=&type=`
  - `GET /api/v1/nodes/{id}`
  - `GET /api/v1/nodes/{id}/neighbors`
  - `GET /api/v1/edges`
  - `GET /api/v1/edges/{id}`
- **DB operations**:
  - recursive CTEs for neighbor expansion with depth cap
  - node search against `nodes.name` + `node_aliases.normalized_alias`
  - edge filters on `type`, `status`, `confidence`, `scan_id`, `repo_id`
- **UI components**: `Input`, `Command`, `Badge`, `Switch`, `Sheet`, `Tabs`, `Accordion`, custom graph tooltip div
- **Key implementation notes**:
  - no `/api/v1/graph/search`
  - graph payloads are subgraph-only, never unbounded global graph by default
  - `react-force-graph` callbacks drive all interactions:
    - `onNodeClick` opens node panel or expands neighbors
    - `onNodeHover` drives a custom absolutely positioned HTML tooltip
    - `onLinkClick` opens edge detail panel
  - shadcn `Tooltip` is not used on graph elements because graph rendering is canvas/WebGL based
- **Dependencies**: graph APIs, frontend state management

### 7.7 Manual curation

- **Modules involved**: `api/routes/graph.py`, `services/graph.py`, `apps/web/src/features/edges/*`
- **API endpoints**:
  - `PATCH /api/v1/edges/{id}`
- **DB operations**:
  - update `status`, `curation_note`, `curated_by`, `curated_at`
  - preserve evidence array and scan provenance
- **UI components**: `RadioGroup`, `Textarea`, `Button`, `Badge`, `AlertDialog`
- **Key implementation notes**:
  - request body never accepts `actor`
  - response returns the full updated edge object
  - confirmed/rejected state survives rescans
  - rejected edges stay stored and can still be exported or shown when filters request them
- **Dependencies**: auth, graph service, edge detail UI

### 7.8 Export

- **Modules involved**: `api/routes/graph.py`, `services/graph.py`, frontend export modal
- **API endpoints**:
  - `GET /api/v1/export/nodes`
  - `GET /api/v1/export/edges`
  - `GET /api/v1/export/graph`
- **DB operations**:
  - filtered selects using the same filter semantics as graph and list endpoints
- **UI components**: `Dialog`, `Checkbox`, `Select`, `Button`, `Toast`
- **Key implementation notes**:
  - CSV exports flatten evidence into summary columns
  - JSON exports return full nested evidence arrays and metadata
  - export filenames include timestamp and optional scan id
  - no separate metrics export endpoint in MVP
- **Dependencies**: graph query model and frontend filter state

---

## 8. Complete API Contract

### Common conventions

- Base path: `/api/v1`
- Auth header: `Authorization: Bearer <token>`
- Pagination query params:
  - `page` default `1`
  - `page_size` default `25`, max `100`
- Error shape:

```json
{
  "error": {
    "code": "SCAN_NOT_FOUND",
    "message": "Scan job not found",
    "details": {},
    "request_id": "req_123"
  }
}
```

### Error code enum

```json
[
  "SCAN_NOT_FOUND",
  "NODE_NOT_FOUND",
  "EDGE_NOT_FOUND",
  "BITBUCKET_CONNECTION_FAILED",
  "BITBUCKET_AUTH_FAILED",
  "SCAN_ALREADY_RUNNING",
  "INVALID_FILTER",
  "EXPORT_FAILED",
  "UNAUTHORIZED",
  "VALIDATION_ERROR"
]
```

### Common envelopes

```json
{
  "items": [],
  "page": 1,
  "page_size": 25,
  "total": 0
}
```

### Core entity shapes

**Scan summary**

```json
{
  "id": "scan_123",
  "name": "March baseline",
  "status": "running",
  "trigger_type": "manual",
  "total_repos": 20,
  "scanned": 8,
  "failed": 1,
  "created_at": "2026-03-29T10:00:00Z",
  "updated_at": "2026-03-29T10:03:00Z"
}
```

**Node**

```json
{
  "id": "svc:orders-service",
  "type": "Service",
  "name": "orders-service",
  "repo_id": "repo:ARCH/orders-service",
  "aliases": ["orders", "orders-service"],
  "metadata": {
    "framework": "spring-boot",
    "summary": "Handles order lifecycle"
  }
}
```

**Edge**

```json
{
  "id": "edge_1",
  "source_id": "svc:orders-service",
  "target_id": "svc:customer-service",
  "type": "CALLS",
  "confidence": "high",
  "status": "confirmed",
  "evidence": [
    {
      "kind": "code",
      "file": "src/main/java/.../CustomerClient.java",
      "locator": "@FeignClient(name=\"customer-service\")",
      "detail": "Explicit target name",
      "source_scan_id": "scan_123",
      "confidence": "high"
    }
  ],
  "first_seen_scan_id": "scan_100",
  "last_seen_scan_id": "scan_123",
  "curation_note": "Verified with team",
  "curated_by": "mvp-admin",
  "curated_at": "2026-03-29T11:10:00Z",
  "metadata": {}
}
```

### 8.1 Health and auth

#### `GET /api/v1/health/live`

- **Auth**: none
- **Response**

```json
{ "status": "ok" }
```

#### `GET /api/v1/health/ready`

- **Auth**: none
- **Response**

```json
{
  "status": "ok",
  "checks": {
    "database": "ok",
    "worker": {
      "status": "ok",
      "observed_at": "2026-03-29T10:03:00Z",
      "stale_after_seconds": 90
    }
  }
}
```

#### `POST /api/v1/auth/token`

- **Request**

```json
{ "token": "<shared-app-token>" }
```

- **Response**

```json
{
  "access_token": "<shared-app-token>",
  "token_type": "bearer"
}
```

#### `GET /api/v1/auth/me`

- **Response**

```json
{
  "authenticated": true,
  "subject": "mvp-admin"
}
```

### 8.2 Settings

#### `GET /api/v1/settings/bitbucket`

- **Response**

```json
{
  "base_url": "https://bitbucket.internal",
  "username": "svc_archlens",
  "pat_configured": true,
  "verify_ssl": true,
  "project_allowlist": ["ARCH", "PLAT"],
  "repo_allowlist": [
    { "project_key": "ARCH", "slug": "orders-service" }
  ],
  "scan_schedule_cron": "0 2 * * *"
}
```

#### `PUT /api/v1/settings/bitbucket`

- **Request**

```json
{
  "base_url": "https://bitbucket.internal",
  "username": "svc_archlens",
  "pat": "<new-pat-or-empty-to-keep-existing>",
  "verify_ssl": true,
  "project_allowlist": ["ARCH", "PLAT"],
  "repo_allowlist": [
    { "project_key": "ARCH", "slug": "orders-service" }
  ],
  "scan_schedule_cron": "0 2 * * *"
}
```

- **Response**

```json
{
  "saved": true,
  "settings": {
    "base_url": "https://bitbucket.internal",
    "username": "svc_archlens",
    "pat_configured": true,
    "verify_ssl": true,
    "project_allowlist": ["ARCH", "PLAT"],
    "repo_allowlist": [
      { "project_key": "ARCH", "slug": "orders-service" }
    ],
    "scan_schedule_cron": "0 2 * * *"
  }
}
```

#### `POST /api/v1/settings/bitbucket/test`

- **Request**: same shape as PUT
- **Response**

```json
{
  "connected": true,
  "server_version": "8.x",
  "projects_visible": 24
}
```

### 8.3 Bitbucket catalog

#### `GET /api/v1/bitbucket/projects?page=1&page_size=50`

- **Response**

```json
{
  "items": [
    { "id": "1", "key": "ARCH", "name": "Architecture", "description": null }
  ],
  "page": 1,
  "page_size": 50,
  "total": 24
}
```

#### `GET /api/v1/bitbucket/projects/{project_key}/repos?page=1&page_size=50`

- **Response**

```json
{
  "items": [
    {
      "id": "11",
      "project_key": "ARCH",
      "slug": "orders-service",
      "name": "orders-service",
      "default_branch": "main"
    }
  ],
  "page": 1,
  "page_size": 50,
  "total": 17
}
```

### 8.4 Scans

#### `POST /api/v1/scans`

- **Request**

```json
{
  "name": "March baseline scan",
  "project_keys": ["ARCH"],
  "repos": [
    { "project_key": "ARCH", "slug": "orders-service" },
    { "project_key": "ARCH", "slug": "customer-service" }
  ],
  "branch": null,
  "options": {
    "include_ai_summary": false,
    "max_parallel_repos": 4
  }
}
```

- **Behavior**
  - `project_keys` expands to all repos in those projects
  - `repos` explicitly adds individual repos
  - duplicates are removed before row creation
  - `branch: null` means use each repo's default branch

- **Response**

```json
{
  "id": "scan_123",
  "name": "March baseline scan",
  "status": "queued",
  "trigger_type": "manual",
  "total_repos": 2,
  "scanned": 0,
  "failed": 0,
  "created_at": "2026-03-29T10:00:00Z",
  "updated_at": "2026-03-29T10:00:00Z"
}
```

#### `GET /api/v1/scans?page=1&page_size=25&status=running`

- **Filters**: `status`
- **Response**: paginated scan summaries

#### `GET /api/v1/scans/{scan_id}`

- **Response**

```json
{
  "id": "scan_123",
  "name": "March baseline scan",
  "status": "partial",
  "trigger_type": "manual",
  "parameters": {
    "project_keys": ["ARCH"],
    "repos": [],
    "branch": null,
    "options": {
      "include_ai_summary": false,
      "max_parallel_repos": 4
    }
  },
  "total_repos": 20,
  "scanned": 20,
  "failed": 2,
  "error_log": [
    { "repo_slug": "legacy-auth", "message": "clone failed" }
  ],
  "created_at": "2026-03-29T10:00:00Z",
  "updated_at": "2026-03-29T10:30:00Z"
}
```

#### `GET /api/v1/scans/{scan_id}/repos?page=1&page_size=100&status=failed`

- **Filters**: `status`
- **Response**

```json
{
  "items": [
    {
      "repo_id": "repo:ARCH/orders-service",
      "project_key": "ARCH",
      "repo_slug": "orders-service",
      "repo_name": "orders-service",
      "branch": "main",
      "status": "succeeded",
      "warnings": [],
      "retries": 0,
      "started_at": "2026-03-29T10:01:00Z",
      "completed_at": "2026-03-29T10:02:30Z",
      "error_msg": null
    }
  ],
  "page": 1,
  "page_size": 100,
  "total": 20
}
```

#### `POST /api/v1/scans/{scan_id}/retry`

- **Request**

```json
{ "mode": "failed_only" }
```

- **Behavior**
  - requeues only failed repo rows for the same scan id
  - resets those rows to `queued`
  - updates parent scan back to `running` if work remains
  - does not create a new scan id

- **Response**

```json
{
  "id": "scan_123",
  "status": "queued",
  "trigger_type": "retry",
  "total_repos": 20,
  "scanned": 18,
  "failed": 0,
  "updated_at": "2026-03-29T10:35:00Z"
}
```

#### `GET /api/v1/scans/{scan_id}/events`

- **Type**: `text/event-stream`
- **Events**

```json
{
  "event": "repo.updated",
  "data": {
    "scan_id": "scan_123",
    "repo_id": "repo:ARCH/orders-service",
    "status": "running",
    "scanned": 8,
    "failed": 1,
    "total_repos": 20,
    "updated_at": "2026-03-29T10:03:00Z"
  }
}
```

Possible event names:
- `scan.updated`
- `repo.updated`
- `heartbeat`
- `scan.completed`
- `scan.failed`

### 8.5 Graph

#### `GET /api/v1/graph`

- **Query params**
  - `root_node_id` optional
  - `depth` default `1`, max `3`
  - `node_types` comma-separated
  - `edge_types` comma-separated
  - `status` comma-separated
  - `confidence` comma-separated
  - `repo_id` optional
  - `scan_id` optional
  - `q` optional free-text filter applied after root selection

- **Response**

```json
{
  "nodes": [
    {
      "id": "svc:orders-service",
      "type": "Service",
      "name": "orders-service",
      "repo_id": "repo:ARCH/orders-service",
      "aliases": ["orders", "orders-service"],
      "metadata": {
        "summary": "Handles order lifecycle"
      }
    }
  ],
  "edges": [
    {
      "id": "edge_1",
      "source_id": "svc:orders-service",
      "target_id": "svc:customer-service",
      "type": "CALLS",
      "confidence": "high",
      "status": "discovered",
      "evidence": [
        {
          "kind": "code",
          "file": "src/main/java/.../CustomerClient.java",
          "locator": "@FeignClient(name=\"customer-service\")",
          "detail": "Explicit target name",
          "source_scan_id": "scan_123",
          "confidence": "high"
        }
      ],
      "first_seen_scan_id": "scan_123",
      "last_seen_scan_id": "scan_123",
      "curation_note": null,
      "curated_by": null,
      "curated_at": null,
      "metadata": {}
    }
  ]
}
```

### 8.6 Nodes

#### `GET /api/v1/nodes?page=1&page_size=25&type=Service&q=orders`

- **Filters**: `type`, `q`, `repo_id`
- **Response**: paginated node list

#### `GET /api/v1/nodes/{node_id}`

- **Response**

```json
{
  "id": "svc:orders-service",
  "type": "Service",
  "name": "orders-service",
  "repo_id": "repo:ARCH/orders-service",
  "aliases": ["orders", "orders-service"],
  "metadata": {
    "framework": "spring-boot",
    "summary": "Handles order lifecycle"
  }
}
```

#### `GET /api/v1/nodes/{node_id}/neighbors?direction=both&depth=1`

- **Query params**: `direction=in|out|both`, `depth=1..3`, optional edge/status/confidence filters
- **Response**

```json
{
  "root": "svc:orders-service",
  "nodes": [],
  "edges": []
}
```

### 8.7 Edges

#### `GET /api/v1/edges?page=1&page_size=25&type=CALLS&status=discovered&confidence=high`

- **Filters**: `type`, `status`, `confidence`, `source_id`, `target_id`, `scan_id`
- **Response**: paginated edge list using the full edge summary shape

#### `GET /api/v1/edges/{edge_id}`

- **Response**: full edge object

#### `PATCH /api/v1/edges/{edge_id}`

- **Request**

```json
{
  "status": "rejected",
  "note": "False positive: points to external gateway, not customer-service"
}
```

- **Response**

```json
{
  "id": "edge_1",
  "source_id": "svc:orders-service",
  "target_id": "svc:customer-service",
  "type": "CALLS",
  "confidence": "high",
  "status": "rejected",
  "evidence": [
    {
      "kind": "code",
      "file": "src/main/java/.../CustomerClient.java",
      "locator": "@FeignClient(name=\"customer-service\")",
      "detail": "Explicit target name",
      "source_scan_id": "scan_123",
      "confidence": "high"
    }
  ],
  "first_seen_scan_id": "scan_100",
  "last_seen_scan_id": "scan_123",
  "curation_note": "False positive: points to external gateway, not customer-service",
  "curated_by": "mvp-admin",
  "curated_at": "2026-03-29T11:10:00Z",
  "metadata": {}
}
```

### 8.8 Export

#### `GET /api/v1/export/nodes?format=csv&type=Service`

- **Query params**: `format=csv|json`, plus node filters
- **Response**: file stream

#### `GET /api/v1/export/edges?format=json&status=confirmed`

- **Query params**: `format=csv|json`, plus edge filters
- **Response**: file stream

#### `GET /api/v1/export/graph?format=json&root_node_id=svc:orders-service&depth=2`

- **Query params**: same as `GET /graph` plus `format`
- **Response**: file stream of the current filtered subgraph

### Contract notes

- There is **no** `GET /api/v1/graph/search`
- There is **no** `GET /api/v1/metrics/scans`
- All list endpoints follow the common pagination envelope
- All validation failures use `VALIDATION_ERROR`
- All missing resources use resource-specific `*_NOT_FOUND` codes

---

## 9. shadcn/ui Component Plan

| View | Components | Animation guidance |
|---|---|---|
| Scan Management | `Card`, `Table`, `Badge`, `Progress`, `Dialog`, `Form`, `Select`, `Button`, `Tabs`, `Skeleton` | use progress width transitions and row background transitions only |
| Graph Explorer | `Input`, `Command`, `Badge`, `Switch`, `Sheet`, `Separator`, `Tabs`, `Accordion`, `DropdownMenu` | use panel slide-ins with `transition-all duration-200`; no decorative graph motion |
| Node Detail Panel | `Sheet`, `Card`, `Badge`, `Tabs`, `ScrollArea` | right-side state-driven slide-in via Radix data-state classes |
| Edge Detail Panel | `Sheet`, `Badge`, `Textarea`, `RadioGroup`, `Button`, `AlertDialog`, `Accordion` | small state change emphasis after confirm/reject; no library animation dependency |
| Export Modal | `Dialog`, `Checkbox`, `Select`, `Button`, `Alert` | loading pulse only |
| Settings Page | `Card`, `Form`, `Input`, `Switch`, `Alert`, `Button`, `Badge` | inline success/error fades only |
| Global Shell | `Sidebar`, `Breadcrumb`, `Separator`, `Skeleton`, `Toaster` | minimal motion; enterprise feel |

### Graph integration note

- `react-force-graph` renders on canvas/WebGL, so graph interactions must use `onNodeClick`, `onNodeHover`, and `onLinkClick`.
- Detail panels are controlled by React state, not by attaching DOM event handlers to graph-rendered elements.
- Hover tooltips use a custom absolutely positioned `<div>` overlay anchored from graph callback coordinates.
- Do not use shadcn `Tooltip` for graph nodes or links.

### Animation policy

- No `framer-motion`
- Prefer Tailwind classes such as `transition-all duration-200` and Radix animation hooks like `data-[state=open]:animate-in`
- Animation is allowed only for panel transitions, progress changes, and lightweight feedback

---

## 10. Docker Compose & Deployment

### Deployment model

- `api` and `worker` use the same Python image
- only `worker` mounts the repo working directory
- `web` serves a static build
- `db` is PostgreSQL 15+
- startup fails fast if `ARCHLENS_APP_TOKEN` is missing or left as a placeholder value

### Canonical Docker Compose

```yaml
services:
  db:
    image: postgres:15
    environment:
      POSTGRES_DB: archlens
      POSTGRES_USER: archlens
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?POSTGRES_PASSWORD is required}
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U archlens -d archlens"]
      interval: 10s
      timeout: 5s
      retries: 5

  api:
    build:
      context: .
      dockerfile: infra/docker/api.Dockerfile
    environment:
      ARCHLENS_DB_URL: ${ARCHLENS_DB_URL:?ARCHLENS_DB_URL is required}
      ARCHLENS_MIGRATION_DB_URL: ${ARCHLENS_MIGRATION_DB_URL:?ARCHLENS_MIGRATION_DB_URL is required}
      ARCHLENS_APP_TOKEN: ${ARCHLENS_APP_TOKEN:?ARCHLENS_APP_TOKEN is required}
      ARCHLENS_SETTINGS_ENCRYPTION_KEY: ${ARCHLENS_SETTINGS_ENCRYPTION_KEY:?ARCHLENS_SETTINGS_ENCRYPTION_KEY is required}
      ARCHLENS_LOG_LEVEL: ${ARCHLENS_LOG_LEVEL:-INFO}
      ARCHLENS_BITBUCKET_BASE_URL: ${ARCHLENS_BITBUCKET_BASE_URL:-}
      ARCHLENS_BITBUCKET_USERNAME: ${ARCHLENS_BITBUCKET_USERNAME:-}
      ARCHLENS_BITBUCKET_PAT: ${ARCHLENS_BITBUCKET_PAT:-}
      ARCHLENS_BITBUCKET_VERIFY_SSL: ${ARCHLENS_BITBUCKET_VERIFY_SSL:-true}
      ARCHLENS_SCAN_SCHEDULE_CRON: ${ARCHLENS_SCAN_SCHEDULE_CRON:-}
      ARCHLENS_WORKER_HEARTBEAT_INTERVAL_SEC: ${ARCHLENS_WORKER_HEARTBEAT_INTERVAL_SEC:-60}
      ARCHLENS_READY_HEARTBEAT_TTL_SEC: ${ARCHLENS_READY_HEARTBEAT_TTL_SEC:-90}
    depends_on:
      db:
        condition: service_healthy
    command: >
      sh -c "alembic upgrade head && python -m archlens.main"
    ports:
      - "8000:8000"
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/api/v1/health/ready"]
      interval: 15s
      timeout: 5s
      retries: 5

  worker:
    build:
      context: .
      dockerfile: infra/docker/api.Dockerfile
    environment:
      ARCHLENS_DB_URL: ${ARCHLENS_DB_URL:?ARCHLENS_DB_URL is required}
      ARCHLENS_MIGRATION_DB_URL: ${ARCHLENS_MIGRATION_DB_URL:?ARCHLENS_MIGRATION_DB_URL is required}
      ARCHLENS_APP_TOKEN: ${ARCHLENS_APP_TOKEN:?ARCHLENS_APP_TOKEN is required}
      ARCHLENS_SETTINGS_ENCRYPTION_KEY: ${ARCHLENS_SETTINGS_ENCRYPTION_KEY:?ARCHLENS_SETTINGS_ENCRYPTION_KEY is required}
      ARCHLENS_WORKDIR: ${ARCHLENS_WORKDIR:-/app/repo_work}
      ARCHLENS_LOG_LEVEL: ${ARCHLENS_LOG_LEVEL:-INFO}
      ARCHLENS_SCAN_SCHEDULE_CRON: ${ARCHLENS_SCAN_SCHEDULE_CRON:-}
      ARCHLENS_WORKER_HEARTBEAT_INTERVAL_SEC: ${ARCHLENS_WORKER_HEARTBEAT_INTERVAL_SEC:-60}
    depends_on:
      db:
        condition: service_healthy
      api:
        condition: service_healthy  # wait for api to run alembic migrations
    command: ["python", "-m", "archlens.worker_main"]
    volumes:
      - repo_work:/app/repo_work
    healthcheck:
      test: ["CMD", "python", "-m", "archlens.worker_healthcheck"]
      interval: 30s
      timeout: 10s
      retries: 3

  web:
    build:
      context: .
      dockerfile: infra/docker/web.Dockerfile
    environment:
      ARCHLENS_WEB_API_BASE_URL: ${ARCHLENS_WEB_API_BASE_URL:-http://localhost:8000}
    depends_on:
      api:
        condition: service_healthy
    ports:
      - "3000:80"

volumes:
  postgres_data:
  repo_work:
```

### `.env.example`

```dotenv
POSTGRES_PASSWORD=replace-me

ARCHLENS_DB_URL=postgresql+asyncpg://archlens:${POSTGRES_PASSWORD}@db:5432/archlens
ARCHLENS_MIGRATION_DB_URL=postgresql+psycopg2://archlens:${POSTGRES_PASSWORD}@db:5432/archlens
ARCHLENS_APP_TOKEN=replace-with-a-long-random-token
ARCHLENS_SETTINGS_ENCRYPTION_KEY=replace-with-32-byte-key
ARCHLENS_WORKDIR=/app/repo_work
ARCHLENS_LOG_LEVEL=INFO

ARCHLENS_BITBUCKET_BASE_URL=
ARCHLENS_BITBUCKET_USERNAME=
ARCHLENS_BITBUCKET_PAT=
ARCHLENS_BITBUCKET_VERIFY_SSL=true
ARCHLENS_SCAN_SCHEDULE_CRON=
ARCHLENS_WORKER_HEARTBEAT_INTERVAL_SEC=60
ARCHLENS_READY_HEARTBEAT_TTL_SEC=90

ARCHLENS_COPILOT_ENABLED=false
ARCHLENS_COPILOT_MODEL=
ARCHLENS_WEB_API_BASE_URL=http://localhost:8000
```

### Alembic and driver configuration

- App runtime uses `postgresql+asyncpg://...`
- Alembic uses `postgresql+psycopg2://...`
- `psycopg2-binary` is a **dev dependency** and required for migrations
- Migration naming convention: `YYYYMMDDHHMM_<short_description>`
- API startup runs `alembic upgrade head` before the server starts in local compose
- CI runs migrations against a disposable Postgres instance before backend tests

### Config example for app startup

```ini
# alembic.ini usage expectation
sqlalchemy.url = %(ARCHLENS_MIGRATION_DB_URL)s
```

### Local dev vs production

| Mode | Approach |
|---|---|
| Local dev | run web dev server and API/worker locally, or use compose for full-stack validation |
| Integration test | use compose with golden repos and disposable database |
| Production-ish | static web image + API image + worker image + managed Postgres |

### Deployment rules

- Never mount `repo_work` into the API container
- API readiness depends on DB + recent worker heartbeat
- Worker start sequence must requeue stale running jobs and stale repo rows older than 10 minutes
- Credentials should move to a secret manager in non-local environments

---

## 11. Testing Strategy

### Test levels

| Level | Scope | Tooling | Target |
|---|---|---|---|
| Backend unit | normalization, parser helpers, confidence rules, retry logic | `pytest` | 80%+ on analysis and graph logic |
| Backend integration | connector mocks, worker loop, DB persistence, rescan semantics | `pytest`, `respx`, Postgres test DB | all critical flows pass |
| API tests | auth, pagination, error codes, endpoint schemas, SSE | `pytest`, `httpx.AsyncClient` | 100% route coverage for critical endpoints |
| Frontend unit | hooks, filter state, graph transforms, SSE client | `Vitest` | 70%+ |
| Frontend component | dialogs, tables, detail panels, settings forms | `Vitest`, Testing Library | critical views covered |
| Golden repo analysis | expected nodes/edges/evidence/confidence | `pytest` golden tests | all fixtures pass |
| Manual smoke | full scan-create-to-export workflow | scripted checklist | required before Phase 4 exit |

### Golden repository fixtures

Create fixture repositories under `testdata/golden-repos`:

1. `single-service-feign`
   - Feign client to another service
   - expected `CALLS` high-confidence edge
2. `resttemplate-config-url`
   - RestTemplate + config-based URL
   - expected medium/high `CALLS` edge after evidence merge
3. `webclient-external`
   - external host call
   - expected `CALLS -> ExternalSystem`
4. `datasource-postgres`
   - datasource config
   - expected `USES_DB`
5. `kafka-producer-consumer`
   - producer + listener
   - expected `PUBLISHES_TO` and `CONSUMES_FROM`
6. `multi-module-monorepo`
   - repository with multiple Spring Boot modules
   - expected `Repository CONTAINS Service*`
7. `ambiguous-low-confidence`
   - env-only or weak hints
   - expected low-confidence edge only
8. `secrets-in-config`
   - config file with known secret pattern
   - expected skipped file, repo warning, no raw secret persistence
9. `cloud-resource-stub`
   - config or stub IaC file referencing S3/Lambda/API Gateway
   - expected `CloudResource` node or seeded placeholder and `USES_CLOUD_RESOURCE` edge

### CI pipeline

1. install pnpm dependencies
2. install Python dependencies
3. lint/type-check frontend
4. run backend unit tests
5. run backend integration + API tests
6. run frontend tests
7. run golden repo tests
8. emit OpenAPI and verify contract validity
9. in Phase 3+, generate `packages/api-client` and fail on drift
10. build API and web images
11. optional compose smoke test on main branch

### Coverage targets

| Area | Target |
|---|---|
| Analysis pipeline + graph service | 80%+ |
| API routes | 75%+ overall; 100% for scan, graph, and edge patch routes |
| Frontend hooks/utilities | 70%+ |
| Golden repo scenarios | 100% passing |

---

## 12. Security Design

### Secret scrubbing

- `detect-secrets` is required in the analysis pipeline
- `scrub_secrets(repo_path)` runs before config/IaC parsing
- if a file is flagged:
  - mark a warning in `scan_repo_status.warnings`
  - skip that file from parsing
  - continue scanning the repo
- raw config values, secrets, tokens, or full source contents are never persisted to PostgreSQL

### Credential management

- Bitbucket credentials are UI-editable and stored encrypted in `app_settings`
- env vars can bootstrap or override empty settings on first startup
- `GET /api/v1/settings/bitbucket` returns only masked credential state
- encryption key comes from `ARCHLENS_SETTINGS_ENCRYPTION_KEY`
- app token and Bitbucket PAT must not be hardcoded in compose

### Auth and curation identity

- MVP auth is bearer token based
- token subject resolves to `curated_by`
- request bodies never accept free-form actor identity
- if SSO/JWT is introduced later, `sub` becomes the curation identity source without changing the API contract

### Data handling rules

- repo clones are shallow and ephemeral
- only the worker can access cloned repos
- worker deletes each cloned repo after analysis
- logs are structured and redacted
- exports contain metadata only, not source files or secret values

### Transport and platform

- support SSL verification toggle for internal Bitbucket, but default to verification enabled
- support custom CA bundle later if needed; do not disable verification by default in production
- use constant-time token comparison for the shared token

---

## 13. Observability

### Logging

- use structured JSON logging
- every request log includes `request_id`
- every scan log includes `scan_id`
- every repo analysis log includes `repo_id`, `project_key`, `repo_slug`, `stage`, and `duration_ms`
- secret-scan warnings and file skips are logged without printing secret content

### Health and readiness

- `/api/v1/health/live` = process alive
- `/api/v1/health/ready` = database reachable + worker heartbeat fresh
- worker writes heartbeat to `app_settings.worker_heartbeat` every 60 seconds
- readiness considers heartbeat stale after `ARCHLENS_READY_HEARTBEAT_TTL_SEC` seconds

### Metrics and diagnostics

- no dedicated `/metrics/scans` endpoint in MVP
- scan metrics are derived from `scan_jobs` / `scan_repo_status` and surfaced in the UI or logs
- required tracked values:
  - repos scanned
  - repos failed
  - average repo duration
  - total scan duration
  - warning count by scan
  - edge counts by confidence and status

### Operational safeguards

- worker startup runs stale-job recovery:

```sql
UPDATE scan_repo_status
SET status = 'queued', updated_at = NOW()
WHERE status = 'running'
  AND updated_at < NOW() - INTERVAL '10 minutes';

UPDATE scan_jobs
SET status = 'queued', updated_at = NOW()
WHERE status = 'running'
  AND updated_at < NOW() - INTERVAL '10 minutes';
```

- worker healthcheck command validates that the worker loop is active and heartbeat is fresh
- all scan failures are surfaced through `scan_repo_status.error_msg` and `scan_jobs.error_log`

---

## 14. Success Criteria

| Metric | Target | How measured |
|---|---|---|
| Service detection precision | >85% | pilot repo manual validation |
| Service-to-service edge precision | >80% | architect review of detected edges |
| False positive rate | <20% | rejected edges / total edges |
| Scan completion rate | >95% | succeeded repos / total repos |
| Scan time (200 repos) | <30 minutes | wall-clock measurement |
| Graph load time | <3 seconds for ~200 services | browser measurement on graph page |
| Edge curation UX | <2 clicks to confirm/reject | manual UX test |

MVP is done when:
1. a real pilot scan completes successfully
2. the graph represents the known architecture with acceptable precision
3. an architect can inspect evidence and curate edges
4. graph data exports to CSV and JSON
5. the full system starts from `docker compose up`

---

## 15. Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| False positive dependency inference | High | Medium | confidence bands, evidence display, manual curation |
| Service naming drift across repos/config | High | High | canonical name rules + alias table + golden tests |
| Shared config indirection hides real targets | High | Medium | document as MVP limitation; defer shared-config repo support to Phase 2 |
| Secrets in scanned repos | High | High | `detect-secrets`, file skip policy, ephemeral clones |
| Stuck scans after worker restart | Medium | High | stale-job recovery on startup + heartbeat monitoring |
| Bitbucket rate limits or flaky internal SSL | Medium | Medium | exponential backoff, concurrency cap, SSL config |
| Overlarge graph payloads | Medium | Medium | search-first UX, depth caps, filtered subgraphs |
| Cloud resource stub produces incomplete inventory | Medium | Medium | keep scope explicit, allow manual seed, defer deep IaC parsing |
| Contract churn between backend and frontend | Medium | Medium | freeze API shapes before Phase 3 codegen |
| Scope creep into Phase 2/3 features | High | High | strict work-stream boundaries and phased gates |

---

## 16. Open Questions Log

All major open questions are resolved for MVP planning purposes.

| Question | Decision |
|---|---|
| How are Bitbucket credentials stored? | UI-editable, encrypted in `app_settings`, bootstrapped from env vars when empty |
| How is curation identity captured? | Derived from auth token subject (`mvp-admin` in MVP); never accepted from request body |
| Can users scan entire projects and specific repos? | Yes, both are supported in one scan request |
| Which branch is scanned? | Default branch by default; optional single branch override per scan |
| Are shared config repos in scope? | No, deferred to Phase 2 |
| How is scheduled polling implemented? | APScheduler in the worker; cron stored in `app_settings`, seeded from env |
| Is the worker separate from the API? | Yes at runtime in Compose, but same codebase/image; only worker accesses repo clones |
| Which client-generation stack is used? | `openapi-typescript` + `openapi-fetch` in Phase 3 |
| How is AWS resource inventory handled in MVP? | Basic `CloudResource` stub detection + manual seed support; no full IaC parser |
| How does graph UI integrate with shadcn/ui? | `react-force-graph` callbacks drive state; custom HTML tooltip overlays; no DOM-bound tooltip components |

---

## 17. 2-Day Spike

### Objective

Validate the core technical assumptions before Phase 0 by proving that ArchLens can ingest a few real Bitbucket repositories, detect meaningful dependencies, persist graph data, and render a usable graph view.

### Scope

- 3 real Spring Boot repos from Bitbucket Data Center
- shallow clone via PAT
- detect `spring.application.name`, Feign clients, and datasource config
- persist nodes and edges to PostgreSQL
- render a small graph in the React app
- optionally prove one cloud resource stub detection path

### Spike tasks

Day 1:
1. authenticate to Bitbucket DC and clone 3 repos
2. parse `spring.application.name`
3. detect one service-to-service pattern (`@FeignClient`) and one DB pattern
4. write nodes and edges to PostgreSQL

Day 2:
1. render the graph with `react-force-graph`
2. click a node and display basic metadata
3. verify one secret-scrubbing path on a config fixture or synthetic file
4. document findings and adjust assumptions before scaffolding Phase 0

### Spike success criteria

- [ ] Successfully clone 3 repos from Bitbucket DC via PAT
- [ ] Detect at least 1 dependency per repo
- [ ] Store graph data in PostgreSQL using canonical IDs
- [ ] Render a clickable graph in the browser
- [ ] Validate secret-scrubbing behavior on at least one flagged file
- [ ] Complete the spike in 2 days or less

### Spike exit rule

Do **not** start Phase 0 until the spike either passes or produces explicit corrections to this document. If the spike disproves a core assumption, update this development plan first.
