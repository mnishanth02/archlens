# ArchLens Deployment Guide

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Environment Setup](#environment-setup)
3. [Generating Secrets](#generating-secrets)
4. [First Deployment](#first-deployment)
5. [Verifying Deployment](#verifying-deployment)
6. [Updating to a New Version](#updating-to-a-new-version)
7. [Rollback Procedure](#rollback-procedure)
8. [Security Notes](#security-notes)

---

## Prerequisites

### Software Requirements

| Tool | Minimum Version | Check |
|------|----------------|-------|
| Docker Engine | 24.0+ | `docker --version` |
| Docker Compose (Compose v2) | 2.20+ | `docker compose version` |
| Git | 2.30+ | `git --version` |

> **Note**: Docker Desktop for Mac/Windows bundles Compose v2. On Linux, install via
> `sudo apt install docker-compose-plugin` or follow the
> [official docs](https://docs.docker.com/compose/install/).

### Hardware Requirements (Production)

| Resource | Minimum | Recommended |
|----------|---------|-------------|
| CPU | 2 cores | 4+ cores |
| RAM | 4 GB | 8+ GB |
| Disk | 20 GB | 50+ GB SSD |
| Network | Outbound HTTPS to Bitbucket | — |

### Port Requirements

| Port | Service | External? |
|------|---------|-----------|
| 3000 | Web UI (nginx) | Yes — expose to users |
| 8000 | API | No — internal, do not expose publicly |
| 5432 | PostgreSQL | No — **never expose** |

---

## Environment Setup

### 1. Clone the repository

```bash
git clone <repo-url> archlens
cd archlens
```

### 2. Create your `.env` file

```bash
cp .env.example .env
```

### 3. Configure required variables

Open `.env` in a text editor and fill in all values. The required variables are:

| Variable | Description | Example |
|----------|-------------|---------|
| `POSTGRES_PASSWORD` | PostgreSQL superuser password | `s3cur3-db-pass` |
| `ARCHLENS_DB_URL` | Async DB URL (runtime) | `postgresql+asyncpg://archlens:<PASS>@db:5432/archlens` |
| `ARCHLENS_MIGRATION_DB_URL` | Sync DB URL (Alembic) | `postgresql+psycopg2://archlens:<PASS>@db:5432/archlens` |
| `ARCHLENS_APP_TOKEN` | Shared API auth token | *(generate — see below)* |
| `ARCHLENS_SETTINGS_ENCRYPTION_KEY` | Fernet key for credential encryption | *(generate — see below)* |

> **Important**: The password in `POSTGRES_PASSWORD` must match the password in **both** URL variables
> (`ARCHLENS_DB_URL` and `ARCHLENS_MIGRATION_DB_URL`). Update all three together.

Optional variables (defaults shown in `.env.example`):

| Variable | Default | Description |
|----------|---------|-------------|
| `ARCHLENS_LOG_LEVEL` | `INFO` | Log verbosity: `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `ARCHLENS_WORKDIR` | `/app/repo_work` | Worker scratch directory for cloning repos |
| `ARCHLENS_BITBUCKET_BASE_URL` | *(empty)* | Bitbucket Data Center base URL |
| `ARCHLENS_BITBUCKET_USERNAME` | *(empty)* | Bitbucket service account username |
| `ARCHLENS_BITBUCKET_PAT` | *(empty)* | Bitbucket Personal Access Token |
| `ARCHLENS_BITBUCKET_VERIFY_SSL` | `true` | Set `false` only for self-signed certs in dev |
| `ARCHLENS_SCAN_SCHEDULE_CRON` | *(empty)* | Cron expression for automated scans (e.g. `0 2 * * *`) |
| `ARCHLENS_WORKER_HEARTBEAT_INTERVAL_SEC` | `60` | Worker heartbeat frequency |
| `ARCHLENS_READY_HEARTBEAT_TTL_SEC` | `90` | Seconds before worker is considered stale |

> **Bitbucket credentials** can also be configured post-deployment via the UI or API
> (`PUT /api/v1/settings/bitbucket`). Leaving them blank in `.env` is acceptable for initial
> deployment.

---

## Generating Secrets

**Both secrets must be generated before first deployment.** Replace the placeholder values in `.env`.

### App Token

The `ARCHLENS_APP_TOKEN` is a shared bearer token used for API authentication. Generate a
cryptographically random 32-byte hex string:

```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```

Copy the output into `.env`:

```dotenv
ARCHLENS_APP_TOKEN=<paste-generated-value-here>
```

### Encryption Key

The `ARCHLENS_SETTINGS_ENCRYPTION_KEY` is a Fernet-compatible key used to encrypt stored Bitbucket
credentials at rest. Generate it with:

```bash
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

> If `cryptography` is not installed locally: `pip install cryptography` or run via Docker:
> ```bash
> docker run --rm python:3.12-slim python -c \
>   "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
> ```

Copy the output into `.env`:

```dotenv
ARCHLENS_SETTINGS_ENCRYPTION_KEY=<paste-generated-value-here>
```

> ⚠️ **Critical**: If you lose or rotate the encryption key, stored credentials become unreadable
> and must be re-entered. Back up the key securely (e.g., a secrets manager).

---

## First Deployment

### 1. Build images

```bash
docker compose build
```

### 2. Start services (standard)

```bash
docker compose up -d
```

For production with resource limits and restart policies:

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

### 3. Follow startup logs

The API runs `alembic upgrade head` on startup, then starts the server. Watch for completion:

```bash
docker compose logs -f api
# Watch for: "Application startup complete."

docker compose logs -f worker
# Watch for: "Worker ready"
```

Startup typically takes 30–60 seconds on first run (pulling base images, running migrations).

---

## Verifying Deployment

### Health endpoint checks

```bash
# API liveness (returns immediately if the process is alive)
curl -s http://localhost:8000/api/v1/health/live | jq .

# API readiness (checks DB + worker heartbeat)
curl -s http://localhost:8000/api/v1/health/ready | jq .

# Web UI accessible
curl -s -o /dev/null -w "%{http_code}" http://localhost:3000/
# Expected: 200
```

The readiness endpoint (`/api/v1/health/ready`) returns the worker status. If the worker is
still starting, it may return a non-healthy status for up to 90 seconds.

### Container health status

```bash
docker compose ps
# All services should show "healthy" or "(healthy)"
```

### Smoke test

Run the full smoke test checklist to verify end-to-end functionality:
→ See [`docs/smoke-test-checklist.md`](smoke-test-checklist.md)

---

## Updating to a New Version

```bash
# 1. Pull latest code
git pull origin main

# 2. Rebuild images
docker compose build

# 3. Apply any new DB migrations and restart services with zero-downtime rolling update
docker compose up -d
# Docker Compose will restart only changed services.
# The API container runs migrations automatically on startup.

# 4. Verify health
docker compose ps
curl -s http://localhost:8000/api/v1/health/ready | jq .
```

> **Migrations run automatically** via `alembic upgrade head` in the API entrypoint.
> You do not need to run them manually. If a migration fails, the API container exits and logs
> the error — check `docker compose logs api`.

---

## Rollback Procedure

### Rolling back code (no schema changes)

```bash
# 1. Check out the previous version tag/commit
git checkout <previous-tag-or-sha>

# 2. Rebuild and restart
docker compose build
docker compose up -d

# 3. Verify health
curl -s http://localhost:8000/api/v1/health/ready | jq .
```

### Rolling back with a database restore

If the update included schema migrations and you need to roll back completely:

```bash
# 1. Stop api and worker (keep db running)
docker compose stop api worker

# 2. Restore from backup (see docs/backup-restore.md)
docker compose exec -T db psql --username=archlens --dbname=postgres \
  -c "DROP DATABASE archlens;" \
  -c "CREATE DATABASE archlens OWNER archlens;"
docker compose exec -T db pg_restore \
  --username=archlens --dbname=archlens \
  --format=custom --no-password < ./backups/archlens_<TIMESTAMP>.dump

# 3. Check out the matching code version
git checkout <previous-tag-or-sha>

# 4. Rebuild and restart
docker compose build
docker compose up -d
```

---

## Security Notes

- **Never expose port 5432** (PostgreSQL) to the network. The `docker-compose.yml` keeps it
  commented out by default.

- **Never expose port 8000** (API) directly unless behind a reverse proxy with TLS termination.
  The web service (nginx) proxies `/api/` requests to the API internally.

- **Use a service account** for Bitbucket credentials — create a dedicated Bitbucket account with
  minimal permissions (read-only on target projects). Do not use a personal account.

- **Rotate secrets regularly**. When rotating `ARCHLENS_APP_TOKEN`:
  1. Generate a new token.
  2. Update `.env`.
  3. Restart API and worker: `docker compose up -d api worker`.
  4. Update any scripts or CI pipelines that use the old token.

- **Bitbucket PAT encryption** — the PAT is encrypted at rest using the
  `ARCHLENS_SETTINGS_ENCRYPTION_KEY`. Store this key in a secrets manager (Vault, AWS Secrets
  Manager, etc.) rather than on the same host as the database.

- **TLS** — for production, place a TLS-terminating reverse proxy (nginx, Caddy, Traefik) in front
  of port 3000. Do not serve ArchLens over plain HTTP in production.
