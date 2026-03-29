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
| pnpm | 10+ | Monorepo package manager |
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
cd apps/web && pnpm exec tsc -b --noEmit  # type check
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
