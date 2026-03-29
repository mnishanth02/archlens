# Phase 0 — Infrastructure, CI & Root Configuration

> Implementation specification for AI agents. Every file in this section must be created exactly as specified. Rationale and gotchas are included so agents can self-correct.

---

## Table of Contents

1. [Build Order](#1-build-order)
2. [pnpm-workspace.yaml](#2-pnpm-workspaceyaml)
3. [Root package.json](#3-root-packagejson)
4. [tsconfig.base.json](#4-tsconfigbasejson)
5. [.gitignore](#5-gitignore)
6. [.env.example](#6-envexample)
7. [Docker Compose](#7-docker-compose)
8. [api.Dockerfile](#8-apidockerfile)
9. [web.Dockerfile](#9-webdockerfile)
10. [nginx.conf](#10-nginxconf)
11. [GitHub Actions CI](#11-github-actions-ci)
12. [Golden Test Repos](#12-golden-test-repo-fixtures)
13. [packages/api-client Scaffold](#13-packagesapi-client-scaffold)
14. [README.md](#14-readmemd)
15. [Verification Checklist](#15-verification-checklist)

---

## 1. Build Order

Infrastructure files have implicit dependencies. Create them in this order to avoid broken states:

```
Layer 1 (no dependencies — can be parallel):
  ├── .gitignore
  ├── pnpm-workspace.yaml
  ├── tsconfig.base.json
  ├── .env.example
  └── testdata/golden-repos/**/README.md

Layer 2 (depends on Layer 1):
  ├── package.json              (references workspace filter targets)
  ├── packages/api-client/      (must exist for pnpm install to resolve workspace)
  └── eslint.config.mjs         (defined by web scaffold, not this doc)

Layer 3 (depends on Layer 2):
  ├── infra/docker/api.Dockerfile
  ├── infra/docker/web.Dockerfile
  └── infra/docker/nginx.conf

Layer 4 (depends on Layer 3):
  ├── docker-compose.yml        (references Dockerfiles and .env vars)
  └── .github/workflows/ci.yml  (references compose, pnpm, Python)

Layer 5 (depends on everything):
  └── README.md                 (documents the full setup)
```

**Critical**: `pnpm install` at the root will fail unless both `apps/web/package.json` and `packages/api-client/package.json` exist. Create the api-client scaffold before running any pnpm commands.

---

## 2. pnpm-workspace.yaml

**File**: `archlens/pnpm-workspace.yaml`

```yaml
packages:
  - "apps/web"
  - "packages/api-client"
```

### Rationale

- `apps/api` is a Python project managed by `pyproject.toml` and pip/uv. It is **not** a pnpm workspace member.
- `packages/api-client` is an empty scaffold now. It becomes the generated OpenAPI client in Phase 3. Including it from day one means pnpm resolves workspace references correctly when `apps/web` eventually depends on `@archlens/api-client`.

### Gotchas

| Issue | Resolution |
|-------|------------|
| pnpm 9 warns if a workspace glob matches zero packages | Ensure `apps/web/package.json` and `packages/api-client/package.json` exist before running `pnpm install` |
| Trailing slashes in paths | Do NOT include trailing slashes — pnpm treats `"apps/web/"` differently from `"apps/web"` |
| `apps/api` accidentally matched | Verify that no glob like `"apps/*"` is used. List packages explicitly. |

---

## 3. Root package.json

**File**: `archlens/package.json`

```json
{
  "name": "archlens",
  "private": true,
  "type": "module",
  "scripts": {
    "web:dev": "pnpm --filter @archlens/web dev",
    "web:build": "pnpm --filter @archlens/web build",
    "web:test": "pnpm --filter @archlens/web test",
    "web:lint": "pnpm --filter @archlens/web lint",
    "api:dev": "cd apps/api && python -m uvicorn archlens.main:app --reload --host 0.0.0.0 --port 8000",
    "api:test": "cd apps/api && python -m pytest",
    "api:lint": "cd apps/api && ruff check src/ tests/",
    "compose:up": "docker compose up --build",
    "compose:down": "docker compose down",
    "compose:reset": "docker compose down -v && docker compose up --build"
  },
  "engines": {
    "node": ">=20",
    "pnpm": ">=9"
  }
}
```

### Rationale

- **No dependencies at root**: Root `package.json` is for orchestration only. All JS/TS dependencies live in `apps/web` or `packages/api-client`.
- **`"private": true`**: Prevents accidental npm publish of the root.
- **`"type": "module"`**: Aligns with ESM-first approach used by Vite, eslint flat config, and modern tooling.
- **Filter syntax**: `--filter @archlens/web` uses the package name, not the directory path. This is more resilient to directory restructuring.
- **`cd apps/api &&`**: Python scripts are invoked via `cd` because `apps/api` is not a pnpm package. The `cd` ensures `pyproject.toml` is in scope for tool discovery.

### Gotchas

| Issue | Resolution |
|-------|------------|
| `pnpm --filter` fails if package name doesn't match | The web app's `package.json` must have `"name": "@archlens/web"` exactly |
| `cd apps/api` on Windows | pnpm scripts run via `sh` on all platforms in CI. On Windows local dev, use Git Bash or WSL. The `cd` command works in both `sh` and `cmd`. |
| `compose:reset` destroys data | This is intentional — `-v` removes named volumes including `postgres_data`. Document clearly in README. |
| No `devDependencies` at root | Root ESLint config (`eslint.config.mjs`) is consumed by `apps/web`, which holds the eslint devDependency. The root config file is imported by the web app's eslint setup. If root-level linting is needed, add eslint as a root devDependency later. |

---

## 4. tsconfig.base.json

**File**: `archlens/tsconfig.base.json`

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "module": "ESNext",
    "moduleResolution": "bundler",
    "strict": true,
    "esModuleInterop": true,
    "skipLibCheck": true,
    "forceConsistentCasingInFileNames": true,
    "resolveJsonModule": true,
    "isolatedModules": true,
    "noEmit": true,
    "jsx": "react-jsx"
  }
}
```

### Rationale

- **`"moduleResolution": "bundler"`**: Required for Vite. Do NOT use `"node"` or `"node16"` — they enforce `.js` extensions in imports which conflicts with Vite's resolver.
- **`"target": "ES2022"`**: Supports top-level `await`, `structuredClone`, and modern syntax. All target browsers and Node 20+ support this.
- **`"isolatedModules": true`**: Required by esbuild/SWC transpilers that process files individually. Without this, TypeScript may allow constructs that fail at build time.
- **`"noEmit": true`**: Vite handles transpilation; tsc is used only for type-checking.
- **`"jsx": "react-jsx"`**: Enables the React 17+ JSX transform (no `import React` needed in every file).
- **`"strict": true`**: Enables all strict checks — `strictNullChecks`, `noImplicitAny`, `strictFunctionTypes`, etc.

### How it's consumed

`apps/web/tsconfig.json` and `packages/api-client/tsconfig.json` extend this:

```json
{
  "extends": "../../tsconfig.base.json",
  "compilerOptions": {
    "baseUrl": ".",
    "paths": {
      "@/*": ["./src/*"]
    }
  },
  "include": ["src"]
}
```

### Gotchas

| Issue | Resolution |
|-------|------------|
| `"module": "ESNext"` + `"moduleResolution": "bundler"` is only valid in TS 5.0+ | Enforce `typescript >= 5.0` in `apps/web/package.json` devDependencies |
| `"paths"` in base config | Do NOT put `paths` in the base config. Path aliases are project-specific and must be in each project's `tsconfig.json`. Vite also needs matching `resolve.alias` in `vite.config.ts`. |

---

## 5. .gitignore

**File**: `archlens/.gitignore`

```gitignore
# === Python ===
__pycache__/
*.py[cod]
*$py.class
*.egg-info/
*.egg
.venv/
venv/
.mypy_cache/
.ruff_cache/
.pytest_cache/
htmlcov/
.coverage
.coverage.*
dist/

# === Node.js ===
node_modules/
dist/
.vite/
*.tsbuildinfo

# === Environment ===
.env
.env.local
.env.*.local
# Keep .env.example tracked
!.env.example

# === Docker ===
# Docker data volumes are managed by compose, not tracked
docker-data/

# === IDE ===
.vscode/
!.vscode/settings.json
!.vscode/extensions.json
.idea/
*.swp
*.swo
*~

# === OS ===
.DS_Store
Thumbs.db
desktop.ini
```

### Rationale

- **`.env` excluded, `.env.example` included**: The negation pattern `!.env.example` ensures the template is always tracked. Real `.env` files with secrets are never committed.
- **`.vscode/settings.json` included**: Allows shared workspace settings (e.g., formatter config, Python interpreter path) to be committed. Individual user settings in other `.vscode/` files are excluded.
- **`dist/` appears twice**: Once under Python (built packages) and once under Node (Vite output). Both are build artifacts.
- **No `*.log` exclusion**: Log files are uncommon in this project structure. Add only if needed.

### Gotchas

| Issue | Resolution |
|-------|------------|
| `.gitignore` negation rules require the parent directory to NOT be ignored | Since we ignore `.vscode/` then un-ignore specific files, git handles this correctly because the negation is on specific files within the ignored directory. However, the `.vscode/` directory must not be committed as a whole first. |
| `docker-data/` is a safety net | Docker Compose uses named volumes (`postgres_data`, `repo_work`), not bind mounts. The `docker-data/` entry catches any future local data directories. |

---

## 6. .env.example

**File**: `archlens/.env.example`

```dotenv
# ========================================
# ArchLens Environment Configuration
# ========================================
# Copy this file to .env and replace placeholder values.
# Variables marked "required" will cause Docker Compose to fail if unset.

# --- PostgreSQL ---
POSTGRES_PASSWORD=replace-me

# --- Database URLs ---
# Async driver for app runtime (FastAPI + SQLAlchemy async)
ARCHLENS_DB_URL=postgresql+asyncpg://archlens:${POSTGRES_PASSWORD}@db:5432/archlens
# Sync driver for Alembic migrations
ARCHLENS_MIGRATION_DB_URL=postgresql+psycopg2://archlens:${POSTGRES_PASSWORD}@db:5432/archlens

# --- Application Security ---
# Shared app token for API authentication (required)
ARCHLENS_APP_TOKEN=replace-with-a-long-random-token
# Fernet-compatible 32-byte key for encrypting stored credentials (required)
ARCHLENS_SETTINGS_ENCRYPTION_KEY=replace-with-32-byte-key

# --- Worker ---
ARCHLENS_WORKDIR=/app/repo_work
ARCHLENS_LOG_LEVEL=INFO

# --- Bitbucket Data Center ---
ARCHLENS_BITBUCKET_BASE_URL=
ARCHLENS_BITBUCKET_USERNAME=
ARCHLENS_BITBUCKET_PAT=
ARCHLENS_BITBUCKET_VERIFY_SSL=true

# --- Scheduling ---
ARCHLENS_SCAN_SCHEDULE_CRON=
ARCHLENS_WORKER_HEARTBEAT_INTERVAL_SEC=60
ARCHLENS_READY_HEARTBEAT_TTL_SEC=90

# --- AI (optional) ---
ARCHLENS_COPILOT_ENABLED=false
ARCHLENS_COPILOT_MODEL=

# --- Frontend ---
# Base URL the web app uses to reach the API (build-time for nginx proxy, not baked into JS)
ARCHLENS_WEB_API_BASE_URL=http://localhost:8000
```

### Configuration Rationale

| Variable | Why | Used By |
|----------|-----|---------|
| `POSTGRES_PASSWORD` | Shared between the `db` service (sets password) and the DB URL vars (connects with password). Using `${POSTGRES_PASSWORD}` in the URL vars means only one place to change. | db, api, worker |
| `ARCHLENS_DB_URL` | `asyncpg` driver for SQLAlchemy async sessions. Must use `postgresql+asyncpg://`. | api, worker |
| `ARCHLENS_MIGRATION_DB_URL` | `psycopg2` driver for Alembic (which is synchronous). Must use `postgresql+psycopg2://`. | api (at startup) |
| `ARCHLENS_APP_TOKEN` | Bearer token for MVP auth. Compose `${VAR:?msg}` syntax ensures it's set. | api, worker |
| `ARCHLENS_SETTINGS_ENCRYPTION_KEY` | Used to encrypt Bitbucket PAT before storing in `app_settings`. Must be a valid Fernet key (32 bytes, base64-encoded). | api, worker |
| `ARCHLENS_WORKDIR` | Directory where worker clones repos. Only worker container mounts this volume. | worker |
| `ARCHLENS_WEB_API_BASE_URL` | Used at build time or by nginx config for API proxy upstream. Not baked into JS bundle — nginx proxies `/api/` to the API service. | web |

### Gotchas

| Issue | Resolution |
|-------|------------|
| `${POSTGRES_PASSWORD}` interpolation in `.env` | Docker Compose interpolates `${VAR}` in `.env` files. This works. However, if using `docker compose --env-file`, the interpolation happens at compose level, not shell level. Test that `ARCHLENS_DB_URL` resolves correctly. |
| Two DB URL vars | Alembic cannot use `asyncpg`. The migration URL MUST use `psycopg2`. Agents must never consolidate these into one variable. |
| `replace-me` placeholders | Document that users must change all `replace-*` values. `docker compose up` will fail immediately with `ARCHLENS_APP_TOKEN:?` error if `.env` is missing. |
| Fernet key generation | Document in README: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |

---

## 7. Docker Compose

**File**: `archlens/docker-compose.yml`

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
      test: ["CMD", "curl", "-f", "http://localhost:8000/api/v1/health/live"]
      interval: 15s
      timeout: 5s
      retries: 5
      start_period: 30s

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
        condition: service_healthy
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
    depends_on:
      api:
        condition: service_healthy
    ports:
      - "3000:80"

volumes:
  postgres_data:
  repo_work:
```

### Service Architecture

```
┌─────────┐     ┌─────────┐     ┌──────────┐     ┌─────────┐
│   web   │────▶│   api   │────▶│    db    │◀────│ worker  │
│ :3000   │     │ :8000   │     │ :5432    │     │         │
│ (nginx) │     │(uvicorn)│     │(postgres)│     │(python) │
└─────────┘     └─────────┘     └──────────┘     └─────────┘
                                                      │
                                                 repo_work
                                                  (volume)
```

### Startup Sequence

1. **db** starts and runs PostgreSQL healthcheck (`pg_isready`)
2. **api** starts after db is healthy → runs `alembic upgrade head` → starts uvicorn
3. **worker** starts after both db healthy AND api healthy (api being healthy means migrations ran)
4. **web** starts after api is healthy (nginx proxies `/api/` to api)

### Configuration Rationale

| Design Decision | Why |
|-----------------|-----|
| `context: .` (monorepo root) | Both Dockerfiles need files from multiple directories. Setting context to repo root allows `COPY apps/api/...` and `COPY apps/web/...` |
| `${VAR:?msg}` for required vars | Docker Compose fails immediately with a clear error instead of starting with empty strings. Security-critical vars like `ARCHLENS_APP_TOKEN` must never be empty. |
| `${VAR:-default}` for optional vars | Provides sensible defaults. Empty string `:-` is used for truly optional vars like Bitbucket config. |
| Worker depends on api healthy | The worker must not start until migrations have run. Since the api service runs `alembic upgrade head` before starting, waiting for api healthy guarantees the schema is ready. |
| Separate `repo_work` volume | Only the worker needs filesystem access for cloning repos. The api container never sees cloned repos (security boundary). |
| `start_period: 30s` on api | Alembic migrations may take 10-20 seconds on first run. The `start_period` prevents the healthcheck from marking the container unhealthy before it has a chance to start. |
| Healthcheck uses `/health/live` not `/health/ready` | The api healthcheck should only verify the process is running. `/health/ready` checks worker heartbeat which would create a circular dependency (api waits for worker → worker waits for api). |
| `curl` in api healthcheck | The api Dockerfile installs curl. Alternative: use `python -c "import urllib.request; ..."` to avoid the curl dependency. |
| web has no environment vars | The nginx config is baked into the image at build time. API proxy target is hardcoded to `http://api:8000` in nginx.conf (Docker network DNS). No runtime env interpolation needed. |

### Gotchas

| Issue | Resolution |
|-------|------------|
| `alembic upgrade head` needs `alembic.ini` in the working directory | The api.Dockerfile must `COPY alembic.ini` and set `WORKDIR` to the directory containing it. The api app's `WORKDIR` should be `/app` and `alembic.ini` should be at `/app/alembic.ini`. |
| Worker healthcheck script must exist | `archlens.worker_healthcheck` is a Python module that checks if the worker loop is alive. It must be created in Phase 0 even if it's a stub that always returns 0. |
| Docker Compose v2 vs v1 | Use `docker compose` (v2, no hyphen). The file uses Compose Specification format (no `version:` key). |
| Named volumes persist across `docker compose down` | Only `docker compose down -v` removes volumes. The `compose:reset` script handles this. |
| `sh -c` command for api | Required because we chain two commands (`alembic` then `uvicorn`). Without `sh -c`, Docker tries to execute the string as a single binary. |
| Port conflicts | 5432 (postgres), 8000 (api), 3000 (web) must be free on the host. Document in README. |

---

## 8. api.Dockerfile

**File**: `archlens/infra/docker/api.Dockerfile`

```dockerfile
# ============================================================
# API / Worker image — shared by both 'api' and 'worker' services
# ============================================================
FROM python:3.11-slim AS base

# Install system dependencies:
# - git: needed for cloning repositories (worker)
# - curl: needed for healthcheck HTTP calls (api)
# - libpq-dev + gcc: needed to build psycopg2 from source if binary wheel is unavailable
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        git \
        curl \
        libpq-dev \
        gcc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy dependency specification first (Docker layer caching)
COPY apps/api/pyproject.toml ./pyproject.toml

# Install Python dependencies
# Using pip install with the project's pyproject.toml
RUN pip install --no-cache-dir -e ".[dev]" 2>/dev/null || pip install --no-cache-dir .

# Copy Alembic configuration
COPY apps/api/alembic.ini ./alembic.ini

# Copy application source code
COPY apps/api/src/ ./src/

# Copy test files (needed for golden repo tests in CI, optional for prod)
COPY apps/api/tests/ ./tests/

# Expose API port
EXPOSE 8000

# Default CMD runs the API server
# Overridden in docker-compose.yml for:
#   - api: sh -c "alembic upgrade head && python -m archlens.main"
#   - worker: python -m archlens.worker_main
CMD ["python", "-m", "uvicorn", "archlens.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### Layer Caching Strategy

```
Layer 1: python:3.11-slim           (cached unless base image changes)
Layer 2: apt-get install            (cached unless system deps change)
Layer 3: COPY pyproject.toml        (busted only when deps change)
Layer 4: pip install                (busted only when deps change)
Layer 5: COPY alembic.ini           (busted when alembic config changes)
Layer 6: COPY src/                  (busted on every code change — expected)
Layer 7: COPY tests/                (busted on every test change)
```

**Key insight**: By copying `pyproject.toml` before source code, Docker caches the expensive `pip install` layer. Code changes don't trigger dependency reinstallation.

### Rationale

| Decision | Why |
|----------|-----|
| `python:3.11-slim` | Matches the Python version in `pyproject.toml`. `-slim` reduces image size by ~400MB vs full image. |
| `git` installed | The worker clones repos via `git clone`. Without git, `subprocess.run(["git", "clone", ...])` fails. |
| `curl` installed | Used by Docker healthcheck: `curl -f http://localhost:8000/api/v1/health/live`. |
| `libpq-dev` + `gcc` | `psycopg2-binary` usually provides a pre-built wheel, but if the platform doesn't have one, these allow building from source. Can be removed in a multi-stage build for smaller prod images. |
| `WORKDIR /app` | Alembic expects `alembic.ini` in the current directory. Setting WORKDIR to `/app` and copying `alembic.ini` there ensures `alembic upgrade head` works without path arguments. |
| `pip install -e ".[dev]"` with fallback | The `-e` (editable) install works for development. The fallback `pip install .` handles cases where the `[dev]` extra doesn't exist yet in early Phase 0. |
| Tests copied into image | Needed if CI runs tests inside the container. Can be excluded in a production stage later. |

### Gotchas

| Issue | Resolution |
|-------|------------|
| `COPY apps/api/pyproject.toml ./pyproject.toml` fails if context is not monorepo root | Docker build context MUST be the monorepo root (`.`). The compose file sets `context: .`. |
| Alembic can't find migrations | `alembic.ini` must reference the migrations directory relative to WORKDIR. Typical config: `script_location = src/archlens/db/migrations`. Verify this path matches the actual source layout. |
| `src/` layout with namespace package | `COPY apps/api/src/ ./src/` preserves the `src/archlens/` structure. The `pyproject.toml` must declare `packages = [{include = "archlens", from = "src"}]` (or equivalent) so that `python -m archlens.main` resolves correctly. |
| Worker and API share the image | Both services use this Dockerfile. The `command` in `docker-compose.yml` overrides `CMD`. This is efficient (one build, two containers) but means the API container has `git` installed even though it doesn't need it. Acceptable for MVP. |

---

## 9. web.Dockerfile

**File**: `archlens/infra/docker/web.Dockerfile`

```dockerfile
# ============================================================
# Web frontend — multi-stage build
# Stage 1: Build React app with Vite
# Stage 2: Serve static files with nginx
# ============================================================

# --- Stage 1: Build ---
FROM node:20-slim AS builder

# Install pnpm
RUN corepack enable && corepack prepare pnpm@latest --activate

WORKDIR /workspace

# Copy workspace configuration files first (layer caching)
COPY pnpm-workspace.yaml ./
COPY package.json ./
COPY .npmrc* ./

# Copy package.json files for all workspace packages
# (pnpm needs these to resolve the dependency graph)
COPY apps/web/package.json apps/web/
COPY packages/api-client/package.json packages/api-client/

# Install dependencies (cached unless package.json or lockfile changes)
COPY pnpm-lock.yaml* ./
RUN pnpm install --frozen-lockfile 2>/dev/null || pnpm install

# Copy TypeScript configs
COPY tsconfig.base.json ./
COPY apps/web/tsconfig.json apps/web/
COPY apps/web/tsconfig.app.json* apps/web/
COPY apps/web/tsconfig.node.json* apps/web/

# Copy source code and build configuration
COPY apps/web/vite.config.ts apps/web/
COPY apps/web/index.html apps/web/
COPY apps/web/src/ apps/web/src/
COPY apps/web/public/ apps/web/public/

# Copy api-client source if it exists (will be needed in Phase 3+)
COPY packages/api-client/src/ packages/api-client/src/

# Build the web app
WORKDIR /workspace/apps/web
RUN pnpm build

# --- Stage 2: Serve ---
FROM nginx:alpine AS production

# Remove default nginx config
RUN rm /etc/nginx/conf.d/default.conf

# Copy custom nginx config
COPY infra/docker/nginx.conf /etc/nginx/conf.d/default.conf

# Copy built static files from builder stage
COPY --from=builder /workspace/apps/web/dist /usr/share/nginx/html

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
```

### Multi-Stage Build Rationale

```
Stage 1 (builder): ~1.2 GB
  node:20-slim + pnpm + node_modules + source + build tools
  ↓ only dist/ folder is carried forward
Stage 2 (production): ~40 MB
  nginx:alpine + static HTML/JS/CSS files
```

The final image contains NO Node.js, no `node_modules`, no source code — only the compiled static assets and nginx.

### Layer Caching Strategy (Stage 1)

```
Layer 1: node:20-slim + pnpm        (cached unless Node version changes)
Layer 2: workspace + package.json   (busted when workspace config changes)
Layer 3: pnpm install               (busted when dependencies change)
Layer 4: tsconfig files             (busted when TS config changes)
Layer 5: source code + build        (busted on every code change)
```

### Rationale

| Decision | Why |
|----------|-----|
| `corepack enable` for pnpm | Node 20 ships with corepack. This avoids installing pnpm via npm and ensures version consistency. |
| Copy workspace files before app source | pnpm workspace requires `pnpm-workspace.yaml` and all member `package.json` files to resolve dependencies. Copying these first enables Docker layer caching for the install step. |
| `pnpm install --frozen-lockfile` with fallback | `--frozen-lockfile` fails if `pnpm-lock.yaml` doesn't exist (true in early Phase 0). The fallback `pnpm install` generates the lockfile. Once the lockfile exists, remove the fallback. |
| Build in `/workspace/apps/web` | Vite resolves `tsconfig.base.json` via `"extends": "../../tsconfig.base.json"`. The directory structure must match the monorepo layout. |
| `nginx:alpine` for serving | Alpine-based nginx is ~7MB. Perfect for serving static files. No need for Node.js at runtime. |
| Custom nginx.conf replaces default | The default nginx config doesn't handle SPA routing. Our config adds `try_files` for React Router and `/api/` proxy. |
| `COPY apps/web/public/` | Vite copies `public/` contents to `dist/` at build time. This includes favicons, manifest, etc. |

### Gotchas

| Issue | Resolution |
|-------|------------|
| `COPY apps/web/public/ apps/web/public/` fails if `public/` doesn't exist | Create an empty `apps/web/public/` directory in the web scaffold, or use `COPY apps/web/public/ apps/web/public/ 2>/dev/null` (won't work in Dockerfile). Alternative: use a `.dockerignore` or ensure the directory exists. Simplest: create `apps/web/public/.gitkeep`. |
| pnpm workspace resolution in Docker | All workspace member `package.json` files must be present before `pnpm install`. Missing `packages/api-client/package.json` causes install failure. |
| `tsconfig.app.json` may not exist | The glob pattern `tsconfig.app.json*` uses a wildcard to avoid COPY failure if the file doesn't exist. If Vite scaffold doesn't create it, this line safely no-ops. |
| Vite base path | If the app is served from a subpath, set `base` in `vite.config.ts`. For root (`/`), the default is fine. |
| Build output directory | Vite outputs to `dist/` by default. The COPY in stage 2 assumes this. If `vite.config.ts` changes `build.outDir`, update the Dockerfile. |

---

## 10. nginx.conf

**File**: `archlens/infra/docker/nginx.conf`

```nginx
server {
    listen 80;
    server_name _;

    root /usr/share/nginx/html;
    index index.html;

    # API proxy — forwards /api/ requests to the FastAPI backend
    location /api/ {
        proxy_pass http://api:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # SSE support — disable buffering for streaming responses
        proxy_buffering off;
        proxy_cache off;
        proxy_read_timeout 86400s;
    }

    # SPA fallback — serves index.html for all non-file routes
    # This enables React Router client-side routing
    location / {
        try_files $uri $uri/ /index.html;
    }

    # Cache static assets aggressively
    location ~* \.(js|css|png|jpg|jpeg|gif|ico|svg|woff|woff2|ttf|eot)$ {
        expires 1y;
        add_header Cache-Control "public, immutable";
        try_files $uri =404;
    }

    # Security headers
    add_header X-Content-Type-Options nosniff;
    add_header X-Frame-Options DENY;
    add_header Referrer-Policy strict-origin-when-cross-origin;

    # Gzip compression
    gzip on;
    gzip_types text/plain text/css application/json application/javascript text/xml application/xml text/javascript image/svg+xml;
    gzip_min_length 256;
}
```

### Rationale

| Directive | Why |
|-----------|-----|
| `server_name _` | Matches any hostname. Appropriate for internal tool behind a load balancer. |
| `proxy_pass http://api:8000` | `api` resolves via Docker Compose's internal DNS. No trailing slash after `http://api:8000` means the `/api/` prefix is preserved in the upstream request. |
| `proxy_buffering off` | **Critical for SSE**. Without this, nginx buffers the SSE stream and the browser receives events in chunks instead of real-time. The scan progress endpoint (`/api/v1/scans/{id}/events`) requires this. |
| `proxy_read_timeout 86400s` | SSE connections are long-lived (up to 24 hours). Default nginx timeout (60s) would kill SSE connections prematurely. |
| `try_files $uri $uri/ /index.html` | The SPA routing rule. When a user navigates to `/scans/123`, nginx checks for a file at that path, then falls back to `index.html`. React Router then handles the route client-side. |
| Static asset caching | Vite outputs content-hashed filenames (e.g., `index-a1b2c3.js`). These can be cached forever (`immutable`). Cache-busting happens automatically when content changes. |
| Gzip | Reduces JS/CSS transfer size by 60-80%. Essential for page load performance. |

### Gotchas

| Issue | Resolution |
|-------|------------|
| `proxy_pass` trailing slash behavior | `proxy_pass http://api:8000;` (no trailing slash) preserves the original URI. A request to `/api/v1/health/live` is forwarded as `/api/v1/health/live`. If you add a trailing slash (`http://api:8000/`), nginx strips the `/api/` prefix. FastAPI routes expect the `/api/` prefix, so do NOT add a trailing slash. |
| SSE drops after 60 seconds | Without `proxy_buffering off` and extended `proxy_read_timeout`, SSE connections silently close. This is the #1 nginx + SSE debugging issue. |
| `try_files` catches API routes | The `location /api/` block is evaluated first because nginx uses longest-prefix matching. API requests never hit the `try_files` rule. |
| Docker DNS resolution | `api` hostname only resolves inside the Docker Compose network. If running nginx outside Docker, change to `localhost:8000` or the appropriate host. |
| Gzip for JSON API responses | The `gzip_types` includes `application/json`. This compresses API responses proxied through nginx. Beneficial for large graph payloads. |

---

## 11. GitHub Actions CI

**File**: `archlens/.github/workflows/ci.yml`

```yaml
name: CI

on:
  push:
    branches: [main]
  pull_request:
    branches: [main]

concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true

jobs:
  # ──────────────────────────────────────────────
  # Backend: Python lint, typecheck, test
  # ──────────────────────────────────────────────
  backend:
    runs-on: ubuntu-latest

    services:
      postgres:
        image: postgres:15
        env:
          POSTGRES_DB: archlens_test
          POSTGRES_USER: archlens
          POSTGRES_PASSWORD: testpassword
        ports:
          - 5432:5432
        options: >-
          --health-cmd "pg_isready -U archlens -d archlens_test"
          --health-interval 10s
          --health-timeout 5s
          --health-retries 5

    env:
      ARCHLENS_DB_URL: postgresql+asyncpg://archlens:testpassword@localhost:5432/archlens_test
      ARCHLENS_MIGRATION_DB_URL: postgresql+psycopg2://archlens:testpassword@localhost:5432/archlens_test
      ARCHLENS_APP_TOKEN: ci-test-token-not-a-real-secret
      ARCHLENS_SETTINGS_ENCRYPTION_KEY: ci-test-key-00000000000000000000
      ARCHLENS_WORKDIR: /tmp/archlens_repo_work
      ARCHLENS_LOG_LEVEL: WARNING

    steps:
      - uses: actions/checkout@v4

      - name: Set up Python 3.11
        uses: actions/setup-python@v5
        with:
          python-version: "3.11"

      - name: Cache pip packages
        uses: actions/cache@v4
        with:
          path: ~/.cache/pip
          key: pip-${{ runner.os }}-${{ hashFiles('apps/api/pyproject.toml') }}
          restore-keys: |
            pip-${{ runner.os }}-

      - name: Install dependencies
        working-directory: apps/api
        run: |
          python -m pip install --upgrade pip
          pip install -e ".[dev]"

      - name: Lint with ruff
        working-directory: apps/api
        run: |
          ruff check src/ tests/
          ruff format --check src/ tests/

      - name: Type check with mypy
        working-directory: apps/api
        run: mypy src/

      - name: Run Alembic migrations
        working-directory: apps/api
        run: alembic upgrade head

      - name: Run tests with pytest
        working-directory: apps/api
        run: python -m pytest --tb=short -q

  # ──────────────────────────────────────────────
  # Frontend: lint, typecheck, test
  # ──────────────────────────────────────────────
  frontend:
    runs-on: ubuntu-latest

    steps:
      - uses: actions/checkout@v4

      - name: Set up Node.js 20
        uses: actions/setup-node@v4
        with:
          node-version: "20"

      - name: Install pnpm
        uses: pnpm/action-setup@v4
        with:
          version: 9

      - name: Get pnpm store directory
        shell: bash
        run: echo "STORE_PATH=$(pnpm store path --silent)" >> $GITHUB_ENV

      - name: Cache pnpm store
        uses: actions/cache@v4
        with:
          path: ${{ env.STORE_PATH }}
          key: pnpm-${{ runner.os }}-${{ hashFiles('pnpm-lock.yaml') }}
          restore-keys: |
            pnpm-${{ runner.os }}-

      - name: Install dependencies
        run: pnpm install --frozen-lockfile

      - name: Lint
        run: pnpm web:lint

      - name: Type check
        run: pnpm --filter @archlens/web exec tsc --noEmit

      - name: Run tests
        run: pnpm web:test

  # ──────────────────────────────────────────────
  # Docker: verify all images build successfully
  # ──────────────────────────────────────────────
  docker:
    runs-on: ubuntu-latest

    steps:
      - uses: actions/checkout@v4

      - name: Build API image
        run: docker build -f infra/docker/api.Dockerfile -t archlens-api:ci .

      - name: Build Web image
        run: docker build -f infra/docker/web.Dockerfile -t archlens-web:ci .
```

### Job Architecture

```
┌───────────┐  ┌────────────┐  ┌──────────┐
│  backend  │  │  frontend  │  │  docker   │
│           │  │            │  │           │
│ Python    │  │ Node/pnpm  │  │ Build     │
│ 3.11      │  │ 20         │  │ images    │
│           │  │            │  │           │
│ + Postgres│  │ lint       │  │ api.Dock  │
│   service │  │ tsc        │  │ web.Dock  │
│           │  │ vitest     │  │           │
│ ruff      │  │            │  │ (no push) │
│ mypy      │  │            │  │           │
│ alembic   │  │            │  │           │
│ pytest    │  │            │  │           │
└───────────┘  └────────────┘  └──────────┘
     All three jobs run in parallel
```

### Configuration Rationale

| Decision | Why |
|----------|-----|
| `concurrency` with `cancel-in-progress` | Cancels running CI for the same branch when a new push arrives. Saves CI minutes on rapid pushes. |
| Service container for PostgreSQL | GitHub Actions service containers run alongside the job. The backend job needs a real PostgreSQL for migration and integration tests. `localhost:5432` connects to the service container. |
| `working-directory: apps/api` | Scopes each step to the Python project. `pyproject.toml`, `alembic.ini`, and `src/` are all relative to this directory. |
| `pnpm/action-setup@v4` | Official pnpm GitHub Action. Handles installation and caching integration. Version 9 is pinned explicitly. |
| `pnpm install --frozen-lockfile` | Fails if `pnpm-lock.yaml` is out of sync with `package.json`. Ensures reproducible builds. |
| `tsc --noEmit` as separate step | Type checking is separate from linting. ESLint checks code style; tsc catches type errors. Both are required. |
| Docker job builds without push | Phase 0 only verifies that Dockerfiles build successfully. No registry push. This catches Dockerfile syntax errors, missing COPY sources, and build failures early. |
| `pip install -e ".[dev]"` | Installs both runtime and dev dependencies (ruff, mypy, pytest, etc.) in one command. The `[dev]` extra must be defined in `pyproject.toml`. |
| Cache keys use file hashes | `hashFiles('apps/api/pyproject.toml')` and `hashFiles('pnpm-lock.yaml')` ensure caches are busted only when dependencies change. |

### Service Container Details (PostgreSQL)

```yaml
services:
  postgres:
    image: postgres:15
    env:
      POSTGRES_DB: archlens_test     # Creates DB on startup
      POSTGRES_USER: archlens        # Creates superuser
      POSTGRES_PASSWORD: testpassword
    ports:
      - 5432:5432                    # Maps to localhost:5432 on the runner
    options: >-
      --health-cmd "pg_isready -U archlens -d archlens_test"
      --health-interval 10s
      --health-timeout 5s
      --health-retries 5
```

**How it works**: GitHub Actions starts the PostgreSQL container before the job steps run. The healthcheck ensures the database is ready before any step executes. The job's `env` block provides connection URLs using `localhost:5432` (not `db:5432` — there's no Docker Compose network in CI).

### Gotchas

| Issue | Resolution |
|-------|------------|
| Service container uses `localhost`, not `db` | In Docker Compose, services communicate via DNS names (`db`). In GitHub Actions, service containers are accessed via `localhost`. The CI env vars use `localhost:5432`. |
| `alembic upgrade head` must run before pytest | Migrations create the schema. Tests query the schema. The step order matters. If a test creates its own schema (e.g., via `CREATE TABLE`), it should use a separate test database or transaction rollback. |
| `ruff format --check` vs `ruff format` | `--check` mode exits non-zero if files need formatting but does NOT modify them. Without `--check`, ruff would reformat files in CI (useless in a read-only context). |
| `pnpm web:lint` resolves to `pnpm --filter @archlens/web lint` | This only works if the root `package.json` script is defined AND `apps/web/package.json` has a `lint` script. Both must exist. |
| Docker build context in CI | `docker build -f infra/docker/api.Dockerfile .` — the `.` at the end sets context to the repo root, same as Docker Compose. |
| `--frozen-lockfile` fails without lockfile | In early Phase 0, `pnpm-lock.yaml` may not exist yet. The first CI run must either generate it or the lockfile must be committed. **Commit `pnpm-lock.yaml` before the first PR.** |
| `mypy` configuration | mypy needs a config (in `pyproject.toml` or `mypy.ini`). Without it, mypy may report many errors or silently skip files. Ensure `[tool.mypy]` is in `pyproject.toml`. |

### Future CI Additions (Not in Phase 0)

- **Phase 1**: Add golden repo test job
- **Phase 3**: Add OpenAPI contract drift check, api-client generation verification
- **Phase 4**: Add compose smoke test on main branch, coverage reporting

---

## 12. Golden Test Repo Fixtures

**Directory**: `archlens/testdata/golden-repos/`

Create 9 fixture directories, each with a `README.md` placeholder. These are populated with actual test files in Phase 1 when the analysis pipeline is implemented.

### Directory Structure

```
testdata/golden-repos/
├── single-service-feign/
│   └── README.md
├── resttemplate-config-url/
│   └── README.md
├── webclient-external/
│   └── README.md
├── datasource-postgres/
│   └── README.md
├── kafka-producer-consumer/
│   └── README.md
├── multi-module-monorepo/
│   └── README.md
├── ambiguous-low-confidence/
│   └── README.md
├── secrets-in-config/
│   └── README.md
└── cloud-resource-stub/
    └── README.md
```

### README.md Template

Each `README.md` follows this template (example for `single-service-feign`):

**File**: `testdata/golden-repos/single-service-feign/README.md`

```markdown
# Golden Repo: single-service-feign

## Purpose
Minimal Spring Boot application with a Feign client dependency on another service.

## Expected Analysis Results
- **Nodes**: 1 Repository, 1 Service (this app), 1 Service (target of Feign client)
- **Edges**: 1 CALLS edge (high confidence)
- **Evidence**: @FeignClient annotation with explicit service name

## Files to Create (Phase 1)
- `pom.xml` — Spring Boot + spring-cloud-openfeign dependency
- `src/main/resources/application.yml` — spring.application.name + feign target config
- `src/main/java/com/example/demo/DemoApplication.java` — @SpringBootApplication
- `src/main/java/com/example/demo/client/CustomerClient.java` — @FeignClient("customer-service")

## Test Assertions
- Service node detected with canonical name from spring.application.name
- CALLS edge to "customer-service" with confidence "high"
- Evidence references the @FeignClient annotation file and locator
```

### All 9 Fixture Descriptions

| Fixture | Purpose | Key Detection | Expected Edges |
|---------|---------|---------------|----------------|
| `single-service-feign` | Feign client to another service | `@FeignClient` annotation | `CALLS` (high) |
| `resttemplate-config-url` | RestTemplate + URL from config | `RestTemplate` + `application.yml` base-url | `CALLS` (medium→high after evidence merge) |
| `webclient-external` | WebClient calling external host | `WebClient.create("https://...")` | `CALLS → ExternalSystem` |
| `datasource-postgres` | Spring datasource config | `spring.datasource.url` in YAML | `USES_DB` (high) |
| `kafka-producer-consumer` | Kafka producer + @KafkaListener | `KafkaTemplate`, `@KafkaListener` | `PUBLISHES_TO` + `CONSUMES_FROM` |
| `multi-module-monorepo` | Multi-module Maven project | Multiple `pom.xml`, parent POM | `CONTAINS` (Repository → Service*) |
| `ambiguous-low-confidence` | Only env var hints, no explicit config | Environment variable name patterns | Edge with confidence `low` |
| `secrets-in-config` | Config file with embedded secret | `detect-secrets` flags the file | File skipped, warning in scan_repo_status |
| `cloud-resource-stub` | S3/Lambda/API Gateway references | Config patterns, ARN-like strings | `CloudResource` node + `USES_CLOUD_RESOURCE` |

### Rationale

- **Placeholders first**: Phase 0 creates the directory structure only. Actual test files (Java source, pom.xml, application.yml) are created in Phase 1 alongside the analysis pipeline.
- **README as specification**: Each README serves as a test specification. When Phase 1 agents populate the fixtures, they use the README to know exactly what files to create and what assertions to write.
- **One concern per fixture**: Each fixture tests one detection pattern. This makes debugging analysis failures straightforward — if `datasource-postgres` fails, the bug is in datasource detection, not Feign or Kafka.

---

## 13. packages/api-client Scaffold

**Directory**: `archlens/packages/api-client/`

### File Structure

```
packages/api-client/
├── package.json
├── tsconfig.json
├── src/
│   └── index.ts
└── README.md
```

### package.json

**File**: `packages/api-client/package.json`

```json
{
  "name": "@archlens/api-client",
  "version": "0.0.0",
  "private": true,
  "type": "module",
  "main": "src/index.ts",
  "scripts": {},
  "dependencies": {},
  "devDependencies": {}
}
```

### tsconfig.json

**File**: `packages/api-client/tsconfig.json`

```json
{
  "extends": "../../tsconfig.base.json",
  "compilerOptions": {
    "baseUrl": ".",
    "outDir": "dist"
  },
  "include": ["src"]
}
```

### src/index.ts

**File**: `packages/api-client/src/index.ts`

```typescript
// Placeholder — this package is populated in Phase 3 via openapi-typescript codegen.
export {};
```

### README.md

**File**: `packages/api-client/README.md`

```markdown
# @archlens/api-client

Auto-generated TypeScript client for the ArchLens API.

## Status

**Phase 0**: Empty scaffold. This package exists to satisfy the pnpm workspace
configuration and allow `apps/web` to declare a workspace dependency in Phase 3.

**Phase 3**: This package will be populated by `openapi-typescript` + `openapi-fetch`
code generation from the FastAPI OpenAPI schema.

## Usage (Phase 3+)

```ts
import { client } from "@archlens/api-client";

const response = await client.GET("/api/v1/health/live");
```
```

### Rationale

| Decision | Why |
|----------|-----|
| `"version": "0.0.0"` | Signals "not yet released". pnpm workspace references don't use semver — they use `workspace:*` protocol. |
| `"private": true` | Prevents accidental npm publish. |
| `"main": "src/index.ts"` | Points directly to TypeScript source. In a workspace, pnpm resolves this without compilation. Vite/esbuild transpile on the fly. |
| `export {}` in index.ts | Valid TypeScript that exports nothing. Prevents "file is not a module" errors. |
| Empty `scripts`, `dependencies`, `devDependencies` | Explicit empty objects prevent pnpm warnings. Phase 3 adds `openapi-typescript` and `openapi-fetch` here. |

### Gotchas

| Issue | Resolution |
|-------|------------|
| `pnpm install` warns about empty package | This is expected and harmless. The package must exist for workspace resolution. |
| `tsc --noEmit` in CI may check this package | If the frontend CI job runs `tsc` at workspace root, it will type-check api-client too. The empty `export {}` passes type checking. |

---

## 14. README.md

**File**: `archlens/README.md`

```markdown
# ArchLens

Architecture discovery and dependency graph platform for enterprise cloud migration
assessment. ArchLens connects to Bitbucket Data Center, scans selected repositories,
detects deployable services and their dependencies, and renders an explainable
architecture graph.

## Prerequisites

| Tool | Version | Purpose |
|------|---------|---------|
| Python | 3.11+ | Backend API and worker |
| Node.js | 20+ | Frontend build tooling |
| pnpm | 9+ | Monorepo package manager |
| Docker | 24+ | Container runtime |
| Docker Compose | v2+ | Multi-service orchestration |

## Quick Start (Docker Compose)

```bash
# 1. Clone the repository
git clone <repo-url> archlens && cd archlens

# 2. Create environment file
cp .env.example .env

# 3. Edit .env — replace all placeholder values
#    Required: POSTGRES_PASSWORD, ARCHLENS_APP_TOKEN, ARCHLENS_SETTINGS_ENCRYPTION_KEY
#    Generate an encryption key:
#    python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

# 4. Start all services
docker compose up --build

# 5. Verify
#    API:  http://localhost:8000/api/v1/health/live
#    Web:  http://localhost:3000
```

### Default Ports

| Service | Port | URL |
|---------|------|-----|
| Web (nginx) | 3000 | http://localhost:3000 |
| API (FastAPI) | 8000 | http://localhost:8000 |
| PostgreSQL | 5432 | localhost:5432 |

## Local Development

### Backend (API)

```bash
cd apps/api

# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# Install dependencies (including dev tools)
pip install -e ".[dev]"

# Set environment variables (or use .env at repo root)
export ARCHLENS_DB_URL=postgresql+asyncpg://archlens:password@localhost:5432/archlens
export ARCHLENS_MIGRATION_DB_URL=postgresql+psycopg2://archlens:password@localhost:5432/archlens
export ARCHLENS_APP_TOKEN=dev-token
export ARCHLENS_SETTINGS_ENCRYPTION_KEY=$(python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")

# Run migrations
alembic upgrade head

# Start API server (with hot reload)
python -m uvicorn archlens.main:app --reload --host 0.0.0.0 --port 8000
```

### Frontend (Web)

```bash
# From repo root
pnpm install
pnpm web:dev

# Or directly
cd apps/web
pnpm dev
```

The dev server runs at http://localhost:5173 with hot module replacement.

### Running Both Locally

For local development without Docker:

1. Start PostgreSQL (via Docker or local install):
   ```bash
   docker run -d --name archlens-db \
     -e POSTGRES_DB=archlens \
     -e POSTGRES_USER=archlens \
     -e POSTGRES_PASSWORD=localdev \
     -p 5432:5432 \
     postgres:15
   ```

2. Start API: `pnpm api:dev` (from repo root)
3. Start Web: `pnpm web:dev` (from repo root)

## Running Migrations

```bash
cd apps/api

# Apply all pending migrations
alembic upgrade head

# Create a new migration (after model changes)
alembic revision --autogenerate -m "describe_the_change"

# Check current migration version
alembic current
```

## Running Tests

### Backend Tests

```bash
# From repo root
pnpm api:test

# Or directly
cd apps/api
python -m pytest

# With verbose output
python -m pytest -v --tb=long

# Run specific test file
python -m pytest tests/unit/test_pipeline.py
```

### Frontend Tests

```bash
# From repo root
pnpm web:test

# Watch mode (during development)
cd apps/web
pnpm test -- --watch
```

### Linting

```bash
# Backend
pnpm api:lint                      # ruff check
cd apps/api && ruff format --check src/ tests/  # format check
cd apps/api && mypy src/           # type check

# Frontend
pnpm web:lint                      # eslint
cd apps/web && pnpm exec tsc --noEmit  # type check
```

## Project Structure

```
archlens/
├── apps/
│   ├── api/                 # FastAPI backend (Python)
│   │   ├── src/archlens/    # Application source
│   │   ├── tests/           # pytest test suite
│   │   ├── pyproject.toml   # Python dependencies
│   │   └── alembic.ini      # Migration configuration
│   └── web/                 # React frontend (TypeScript)
│       ├── src/             # Application source
│       ├── package.json     # Node dependencies
│       └── vite.config.ts   # Build configuration
├── packages/
│   └── api-client/          # Generated API client (Phase 3)
├── testdata/
│   └── golden-repos/        # Test fixture repositories
├── infra/
│   └── docker/              # Dockerfiles and nginx config
├── .github/
│   └── workflows/ci.yml     # GitHub Actions CI
├── docker-compose.yml       # Full-stack orchestration
├── pnpm-workspace.yaml      # Monorepo workspace config
├── tsconfig.base.json       # Shared TypeScript config
├── .env.example             # Environment variable template
└── README.md                # This file
```

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `POSTGRES_PASSWORD` | Yes | — | PostgreSQL password |
| `ARCHLENS_DB_URL` | Yes | — | Async database URL (asyncpg) |
| `ARCHLENS_MIGRATION_DB_URL` | Yes | — | Sync database URL (psycopg2, for Alembic) |
| `ARCHLENS_APP_TOKEN` | Yes | — | Bearer token for API authentication |
| `ARCHLENS_SETTINGS_ENCRYPTION_KEY` | Yes | — | Fernet key for credential encryption |
| `ARCHLENS_WORKDIR` | No | `/app/repo_work` | Worker repo clone directory |
| `ARCHLENS_LOG_LEVEL` | No | `INFO` | Log verbosity |
| `ARCHLENS_BITBUCKET_BASE_URL` | No | — | Bitbucket Data Center URL |
| `ARCHLENS_BITBUCKET_USERNAME` | No | — | Bitbucket service account username |
| `ARCHLENS_BITBUCKET_PAT` | No | — | Bitbucket personal access token |
| `ARCHLENS_BITBUCKET_VERIFY_SSL` | No | `true` | Verify Bitbucket SSL certificates |
| `ARCHLENS_SCAN_SCHEDULE_CRON` | No | — | Cron expression for scheduled scans |
| `ARCHLENS_WORKER_HEARTBEAT_INTERVAL_SEC` | No | `60` | Worker heartbeat frequency |
| `ARCHLENS_READY_HEARTBEAT_TTL_SEC` | No | `90` | Heartbeat staleness threshold |
| `ARCHLENS_COPILOT_ENABLED` | No | `false` | Enable AI enrichment |
| `ARCHLENS_COPILOT_MODEL` | No | — | AI model identifier |
| `ARCHLENS_WEB_API_BASE_URL` | No | `http://localhost:8000` | API URL for web app |

## Docker Compose Services

| Service | Image | Port | Role |
|---------|-------|------|------|
| `db` | postgres:15 | 5432 | PostgreSQL database |
| `api` | archlens-api (custom) | 8000 | FastAPI backend + migrations |
| `worker` | archlens-api (custom) | — | Background scan worker |
| `web` | archlens-web (custom) | 3000 | nginx serving React SPA |

```bash
# Start all services
docker compose up --build

# Stop all services
docker compose down

# Reset (destroys all data)
docker compose down -v && docker compose up --build
```

## License

Internal use only.
```

### Rationale

- **Quick Start is first**: Most readers want to run the project immediately. Docker Compose is the fastest path.
- **Local dev is second**: Developers who need hot reload and debuggers use local dev.
- **Environment variables table**: Complete reference. "Required" column prevents confusion about what must be set.
- **No architecture deep-dive in README**: The development plan (`docs/development-plan.md`) covers architecture. README focuses on getting started.

---

## 15. Verification Checklist

After all Phase 0 infrastructure files are created, run these checks to verify everything works:

### 1. pnpm workspace resolves

```bash
pnpm install
# Expected: installs successfully, creates pnpm-lock.yaml
# No errors about missing workspace packages
```

### 2. Root scripts work

```bash
pnpm web:lint    # Should invoke eslint in apps/web
pnpm web:build   # Should produce apps/web/dist/
pnpm web:test    # Should run vitest
```

### 3. Docker images build

```bash
docker build -f infra/docker/api.Dockerfile -t archlens-api:test .
docker build -f infra/docker/web.Dockerfile -t archlens-web:test .
# Expected: both build successfully
```

### 4. Docker Compose starts

```bash
cp .env.example .env
# Edit .env with real values
docker compose up --build
# Expected:
#   - db: healthy
#   - api: runs alembic, then starts uvicorn, healthy
#   - worker: starts after api healthy, runs worker_main
#   - web: serves on :3000, proxies /api/ to api:8000
```

### 5. Health endpoints respond

```bash
curl http://localhost:8000/api/v1/health/live
# Expected: {"status":"ok"}

curl http://localhost:3000/api/v1/health/live
# Expected: {"status":"ok"} (proxied through nginx)
```

### 6. CI workflow is valid

```bash
# Validate YAML syntax
python -c "import yaml; yaml.safe_load(open('.github/workflows/ci.yml'))"
# Or use actionlint if available
```

### 7. Golden repo directories exist

```bash
ls testdata/golden-repos/
# Expected: 9 directories, each with README.md
```

### 8. .gitignore works

```bash
cp .env.example .env
git status
# Expected: .env is NOT listed (ignored)
# Expected: .env.example IS tracked
```

---

## Appendix A: File Creation Checklist

| # | File | Status |
|---|------|--------|
| 1 | `pnpm-workspace.yaml` | |
| 2 | `package.json` | |
| 3 | `tsconfig.base.json` | |
| 4 | `.gitignore` | |
| 5 | `.env.example` | |
| 6 | `docker-compose.yml` | |
| 7 | `infra/docker/api.Dockerfile` | |
| 8 | `infra/docker/web.Dockerfile` | |
| 9 | `infra/docker/nginx.conf` | |
| 10 | `.github/workflows/ci.yml` | |
| 11 | `testdata/golden-repos/single-service-feign/README.md` | |
| 12 | `testdata/golden-repos/resttemplate-config-url/README.md` | |
| 13 | `testdata/golden-repos/webclient-external/README.md` | |
| 14 | `testdata/golden-repos/datasource-postgres/README.md` | |
| 15 | `testdata/golden-repos/kafka-producer-consumer/README.md` | |
| 16 | `testdata/golden-repos/multi-module-monorepo/README.md` | |
| 17 | `testdata/golden-repos/ambiguous-low-confidence/README.md` | |
| 18 | `testdata/golden-repos/secrets-in-config/README.md` | |
| 19 | `testdata/golden-repos/cloud-resource-stub/README.md` | |
| 20 | `packages/api-client/package.json` | |
| 21 | `packages/api-client/tsconfig.json` | |
| 22 | `packages/api-client/src/index.ts` | |
| 23 | `packages/api-client/README.md` | |
| 24 | `README.md` | |

## Appendix B: Cross-References

- **Development plan**: `docs/development-plan.md` — canonical source of truth for architecture decisions
- **Docker Compose canonical config**: Development plan Section 10
- **Phase 0 entry/exit criteria**: Development plan Section 5
- **CI pipeline spec**: Development plan Section 11
- **Golden repo fixtures spec**: Development plan Section 11 (Testing Strategy)
- **Environment variables**: Development plan Section 10 (`.env.example`)
