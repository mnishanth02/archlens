# Phase 4 — Stream D: Documentation & Runbooks

> **Stream**: D  
> **Phase**: 4 (Production Readiness)  
> **Agent model**: Claude Sonnet 4.6  
> **Dependencies**: None (parallel with A/B/C)  
> **Source of truth**: `docs/development-plan.md` §10–§14, `phase-4-overview.md`

---

## 1. Stream Summary

Stream D closes the final gap between a working local development setup and a system that a new developer or AI agent can deploy, operate, and troubleshoot independently.

**Why this stream exists**: The current README covers local development only. There is no production compose override, no backup procedure, no troubleshooting guide, and no smoke test checklist — the last of which is a hard exit gate for Phase 4 per §11. A deployment without runbooks is not a production deployment; it is a liability.

**What this stream delivers**:
- A `docker-compose.prod.yml` overlay with resource limits, log rotation, restart policies, and production-tuned healthchecks
- A web service healthcheck added to the base `docker-compose.yml` (the only code-adjacent change)
- A deployment guide that takes a new operator from `git clone` to all services healthy
- A backup/restore guide with tested `pg_dump`/`pg_restore` procedures
- An operational runbook covering the six most likely failure modes plus scaling guidance
- A scripted smoke test checklist (Phase 4 exit gate per §11)

**Scope boundary**: Stream D creates new files and adds one healthcheck stanza to `docker-compose.yml`. It does not touch backend source code, tests, CI configuration, or the frontend. All changes are additive except the single `web` service healthcheck addition.

---

## 2. Deliverables

| # | File | Action | Description |
|---|---|---|---|
| 1 | `docker-compose.prod.yml` | **Create** | Production Compose overlay: resource limits, logging, restart policies, healthcheck tuning |
| 2 | `docker-compose.yml` | **Modify** | Add `healthcheck` stanza to the `web` service (lines ~77–85) |
| 3 | `docs/deployment.md` | **Create** | End-to-end deployment guide: prerequisites, first deploy, env setup, updates, verification |
| 4 | `docs/backup-restore.md` | **Create** | Automated backup script, restore procedure, verification, scheduling |
| 5 | `docs/runbook.md` | **Create** | Operational runbook: 6 failure scenarios (Problem/Symptoms/Diagnosis/Resolution), scaling, log patterns |
| 6 | `docs/smoke-test-checklist.md` | **Create** | 12 step-by-step test cases covering full workflow; Phase 4 exit gate per §11 |

---

## 3. Production Compose Override

### 3a. Web Healthcheck Addition (`docker-compose.yml`)

Add the following `healthcheck` block to the `web` service. The nginx container serves static assets and proxies the API; curl to `localhost:8080/` is the correct in-container URL (the service maps `3000:8080`).

```yaml
  web:
    build:
      context: .
      dockerfile: infra/docker/web.Dockerfile
    depends_on:
      api:
        condition: service_healthy
    ports:
      - "3000:8080"
    healthcheck:                                              # ADD THIS BLOCK
      test: ["CMD-SHELL", "curl -f http://localhost:8080/ || exit 1"]
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 15s
```

**Why `start_period: 15s`**: nginx starts fast but the alpine image curl may have a brief cold-start on first request. 15s is conservative but safe.

**Validation after change**: Run `docker compose config` to confirm no YAML parse errors. Run `docker compose up --build web` and confirm `docker compose ps` shows `(healthy)` for the web service.

---

### 3b. Full `docker-compose.prod.yml`

This file is used as an overlay:

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

The overlay **only** contains keys that differ from the base. Docker Compose deep-merges the two files.

```yaml
# docker-compose.prod.yml
# Production overlay — use with: docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
# This file overrides or extends docker-compose.yml for production deployments.
# Do NOT use docker-compose.yml alone in production.

services:

  db:
    restart: unless-stopped
    logging:
      driver: "json-file"
      options:
        max-size: "50m"
        max-file: "5"
    deploy:
      resources:
        limits:
          memory: 1g
          cpus: "1.0"
        reservations:
          memory: 256m
    healthcheck:
      # Tighten in production: fewer retries, longer interval is fine once stable
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 20s

  api:
    restart: unless-stopped
    logging:
      driver: "json-file"
      options:
        max-size: "100m"
        max-file: "10"
    deploy:
      resources:
        limits:
          memory: 1g
          cpus: "2.0"
        reservations:
          memory: 256m
    healthcheck:
      # Production: longer interval (less noise), same retries
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 60s

  worker:
    restart: unless-stopped
    logging:
      driver: "json-file"
      options:
        max-size: "200m"
        max-file: "10"
    deploy:
      resources:
        limits:
          # Worker clones repos; give it more memory headroom
          memory: 2g
          cpus: "2.0"
        reservations:
          memory: 512m
    healthcheck:
      interval: 60s
      timeout: 15s
      retries: 3
      start_period: 30s

  web:
    restart: unless-stopped
    logging:
      driver: "json-file"
      options:
        max-size: "50m"
        max-file: "5"
    deploy:
      resources:
        limits:
          memory: 256m
          cpus: "0.5"
        reservations:
          memory: 64m
    healthcheck:
      interval: 60s
      timeout: 10s
      retries: 3
      start_period: 15s
```

**Design decisions**:

| Decision | Rationale |
|---|---|
| `restart: unless-stopped` | Survives host reboots; stops cleanly on `docker compose down` |
| `json-file` logging driver | Works without external log infra; rotated to prevent disk exhaustion |
| Worker memory limit `2g` | Shallow git clones peak ~200–400 MB per repo; 2 GB handles burst without swapping |
| API memory limit `1g` | FastAPI with SQLAlchemy connection pool, in-memory graph; 1 GB is safe |
| `deploy.resources.reservations` | Guarantees minimum scheduling headroom; prevents OOM on under-provisioned hosts |
| No `ports` override | Ports are inherited from base; do not expose db in production (already commented out) |
| No `volumes` override | `postgres_data` and `repo_work` are unchanged; no bind-mounts in production |

**Resource sizing guidance** (tune per actual host):

| Host RAM | Recommended change |
|---|---|
| 4 GB | Use defaults above |
| 8 GB | Raise worker to `4g`, api to `2g` |
| 16 GB+ | Raise worker to `8g`; run 2 worker replicas |

---

## 4. Deployment Guide Outline

**File**: `docs/deployment.md`

### Structure

```markdown
# ArchLens Deployment Guide

> Target audience: New developer or AI agent deploying ArchLens for the first time.
> Assumes Linux/macOS host with Docker installed.

## Prerequisites

- Docker Engine 24.0+ (`docker --version`)
- Docker Compose v2.20+ (`docker compose version`) — note: "compose" not "compose"
- Git 2.30+
- Host requirements:
  - Minimum: 4 GB RAM, 2 vCPU, 20 GB disk
  - Recommended: 8 GB RAM, 4 vCPU, 50 GB disk
  - Open ports: 3000 (web), 8000 (api, dev only)
  - Port 5432 (db) must NOT be exposed in production
- A Bitbucket Server/Data Center instance accessible from the host
- A personal access token (PAT) with read access to target repositories

## Environment Setup

1. Clone the repository:
   git clone <repo-url> archlens && cd archlens

2. Copy the example env file:
   cp .env.example .env

3. Set required variables (edit .env):
   - POSTGRES_PASSWORD — strong random password
   - ARCHLENS_DB_URL — postgresql+asyncpg://archlens:<POSTGRES_PASSWORD>@db:5432/archlens
   - ARCHLENS_MIGRATION_DB_URL — postgresql+psycopg2://archlens:<POSTGRES_PASSWORD>@db:5432/archlens
   - ARCHLENS_APP_TOKEN — random token (see below)
   - ARCHLENS_SETTINGS_ENCRYPTION_KEY — Fernet key (see below)
   - ARCHLENS_BITBUCKET_BASE_URL — https://bitbucket.example.com
   - ARCHLENS_BITBUCKET_USERNAME — service account username
   - ARCHLENS_BITBUCKET_PAT — personal access token

## Generating Secrets

### App Token
   python3 -c "import secrets; print(secrets.token_hex(32))"

### Encryption Key
   python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   # OR using the helper documented in .env.example

## First Deployment

1. Build images (first time or after code changes):
   docker compose -f docker-compose.yml -f docker-compose.prod.yml build

2. Start services:
   docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d

3. Verify all services are healthy:
   docker compose ps
   # All four services should show "(healthy)" status.
   # Allow up to 60 seconds for api to complete migrations and become healthy.

4. Confirm the web UI is accessible:
   curl -I http://localhost:3000/
   # Expect: HTTP/1.1 200 OK

5. Confirm the API is healthy:
   curl http://localhost:8000/api/v1/health/ready
   # Expect: {"status": "ok", "db": "ok", "worker": "ok"} (or similar)

## Verifying Deployment

Run through items 1–5 of the smoke test checklist in docs/smoke-test-checklist.md.

Minimum verification after any deploy:
  docker compose ps                        # all healthy
  curl -s http://localhost:8000/api/v1/health/ready | python3 -m json.tool
  curl -I http://localhost:3000/

## Updating to a New Version

1. Pull new code:
   git pull origin main

2. Rebuild changed images:
   docker compose -f docker-compose.yml -f docker-compose.prod.yml build

3. Apply migrations and restart:
   docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
   # Compose will restart only changed containers.
   # The api container runs `alembic upgrade head` on startup.

4. Verify:
   docker compose ps
   docker compose logs api --tail=50

## Rollback

1. Note the previous image tag or git commit.
2. docker compose -f docker-compose.yml -f docker-compose.prod.yml down
3. git checkout <previous-tag>
4. docker compose -f docker-compose.yml -f docker-compose.prod.yml build
5. docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
6. Verify migrations: check `docker compose logs api` for "alembic upgrade head" success.

## Security Notes

- Never expose port 5432 (db) in production.
- Rotate ARCHLENS_APP_TOKEN and ARCHLENS_SETTINGS_ENCRYPTION_KEY annually.
- Store secrets in a secret manager (Vault, AWS Secrets Manager, etc.) for
  non-local environments — see §10 of development-plan.md.
- The ARCHLENS_BITBUCKET_PAT should use a service account with read-only access.
```

---

## 5. Backup/Restore Procedures

**File**: `docs/backup-restore.md`

### Automated Backup Script

The script must be embedded verbatim in the document so operators can copy-paste without navigating the repo.

```bash
#!/usr/bin/env bash
# archlens-backup.sh — PostgreSQL backup for ArchLens
# Usage: ./archlens-backup.sh [backup_dir]
# Default backup_dir: ./backups
# Requires: docker, docker compose running in the archlens directory

set -euo pipefail

BACKUP_DIR="${1:-./backups}"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BACKUP_FILE="${BACKUP_DIR}/archlens_${TIMESTAMP}.dump"

mkdir -p "$BACKUP_DIR"

echo "→ Starting backup: $BACKUP_FILE"

# pg_dump in custom format (-Fc) for pg_restore compatibility
docker compose exec -T db \
  pg_dump \
    --username=archlens \
    --dbname=archlens \
    --format=custom \
    --no-password \
  > "$BACKUP_FILE"

echo "→ Backup complete: $BACKUP_FILE ($(du -sh "$BACKUP_FILE" | cut -f1))"

# Verify the backup is not empty
if [ ! -s "$BACKUP_FILE" ]; then
  echo "ERROR: Backup file is empty. Aborting."
  rm -f "$BACKUP_FILE"
  exit 1
fi

# Optional: keep only the last 7 daily backups
find "$BACKUP_DIR" -name "archlens_*.dump" -mtime +7 -delete
echo "→ Old backups pruned (keeping last 7 days)"
```

### Backup Verification

After every backup, verify it is readable:

```bash
# List the contents of the backup (no data restored)
docker compose exec -T db \
  pg_restore --list - < ./backups/archlens_<TIMESTAMP>.dump | head -20

# Verify row counts match (run before and after restore in testing)
docker compose exec db \
  psql -U archlens -d archlens -c "SELECT relname, n_live_tup FROM pg_stat_user_tables ORDER BY relname;"
```

### Restore Procedure

```bash
# 1. Stop the API and worker to prevent writes during restore
docker compose stop api worker

# 2. Drop and recreate the database
docker compose exec db psql -U archlens -d postgres \
  -c "DROP DATABASE IF EXISTS archlens;" \
  -c "CREATE DATABASE archlens OWNER archlens;"

# 3. Restore from backup
docker compose exec -T db \
  pg_restore \
    --username=archlens \
    --dbname=archlens \
    --no-password \
    --verbose \
  < ./backups/archlens_<TIMESTAMP>.dump

# 4. Restart api (runs migrations to ensure schema is current)
docker compose start api

# 5. Wait for api to become healthy, then start worker
docker compose start worker

# 6. Verify
curl http://localhost:8000/api/v1/health/ready
```

**Important restore caveats**:
- Always restore to the same schema version. If restoring to a newer codebase, `alembic upgrade head` (run automatically by api on startup) will apply forward migrations after the data is loaded.
- Do NOT restore to an older codebase than the backup's schema version without manual migration reversal.
- The `repo_work` volume contains ephemeral clone data and does NOT need to be backed up. It is automatically recreated by the worker.

### Scheduling Backups (cron)

```cron
# Run backup daily at 02:00 from the archlens project directory
0 2 * * * cd /opt/archlens && ./scripts/archlens-backup.sh /opt/archlens/backups >> /var/log/archlens-backup.log 2>&1
```

The backup script must live at `scripts/archlens-backup.sh` in the repository (created as part of this stream).

### Backup Storage Guidance

| Environment | Recommendation |
|---|---|
| Local/dev | `./backups/` in project directory |
| Staging/prod | Remote object storage (S3, GCS, Azure Blob) |
| Retention | 7 daily, 4 weekly, 12 monthly |
| Encryption | Encrypt at rest if backup contains real credentials |

---

## 6. Operational Runbook

**File**: `docs/runbook.md`

The runbook uses a strict **Problem → Symptoms → Diagnosis → Resolution** format for every scenario. This structure is optimized for AI agent parsing as well as human triage.

---

### Scenario 1: Worker Heartbeat Stale

**Problem**: The worker is not updating its heartbeat in the database; the API's `/health/ready` endpoint returns degraded status.

**Symptoms**:
- `GET /api/v1/health/ready` returns `{"worker": "stale"}` or `{"status": "degraded"}`
- `docker compose ps` shows worker as `(healthy)` but scans are not progressing
- No new heartbeat log entries in worker logs within the last 90 seconds

**Diagnosis**:
```bash
# Check worker logs for heartbeat activity
docker compose logs worker --tail=100 | grep -i heartbeat

# Check DB for last heartbeat timestamp
docker compose exec db psql -U archlens -d archlens \
  -c "SELECT * FROM worker_heartbeat ORDER BY updated_at DESC LIMIT 1;"

# Check the ready endpoint
curl -s http://localhost:8000/api/v1/health/ready | python3 -m json.tool
```

**Resolution**:
1. If worker container is running but not sending heartbeats, restart it:
   ```bash
   docker compose restart worker
   ```
2. Check worker logs after restart for startup errors:
   ```bash
   docker compose logs worker --since=2m
   ```
3. If the worker repeatedly crashes, check for DB connectivity issues (see Scenario 3).
4. If the worker is stuck processing a scan (no heartbeat due to blocking), check for stale running jobs (see Scenario 2).

---

### Scenario 2: Scan Stuck in Running State

**Problem**: A scan has been in `running` status for more than 10 minutes and is not progressing.

**Symptoms**:
- UI shows a scan as "Running" with no progress for >10 minutes
- `docker compose logs worker --tail=50` shows no activity for the stuck scan
- Worker healthcheck may fail if the scan blocks the event loop

**Diagnosis**:
```bash
# Find scans stuck in running state
docker compose exec db psql -U archlens -d archlens \
  -c "SELECT id, status, started_at, NOW() - started_at AS elapsed FROM scans WHERE status = 'running' ORDER BY started_at;"

# Check worker logs for the stuck scan ID
docker compose logs worker --tail=200 | grep "<scan_id>"
```

**Resolution**:
1. Worker requeues stale running jobs (>10 min) automatically on startup. Restart worker:
   ```bash
   docker compose restart worker
   ```
2. If the scan restarts but fails again, check:
   - Bitbucket connectivity (see Scenario 4)
   - Whether the specific repository is inaccessible
3. To manually fail a stuck scan (last resort):
   ```bash
   docker compose exec db psql -U archlens -d archlens \
     -c "UPDATE scans SET status='failed', error_message='Manually failed - stuck in running' WHERE id='<scan_id>' AND status='running';"
   ```
4. Re-trigger the scan from the UI after resolving the root cause.

---

### Scenario 3: Database Connection Failures

**Problem**: API or worker cannot connect to PostgreSQL.

**Symptoms**:
- `docker compose logs api` shows `sqlalchemy.exc.OperationalError` or `asyncpg.exceptions.CannotConnectNowError`
- `GET /api/v1/health/live` returns 500 or connection refused
- `docker compose ps` shows `db` as `(unhealthy)` or `(starting)`

**Diagnosis**:
```bash
# Check db container status
docker compose ps db

# Check db logs for errors
docker compose logs db --tail=50

# Test connectivity from api container
docker compose exec api python3 -c \
  "import asyncio, asyncpg; asyncio.run(asyncpg.connect('${ARCHLENS_DB_URL}'))"

# Check if postgres data volume is full
docker system df
df -h  # on the host
```

**Resolution**:
1. If db is `(unhealthy)`, restart it:
   ```bash
   docker compose restart db
   # Wait for healthy, then restart api and worker
   docker compose restart api worker
   ```
2. If the disk is full, free space on the host before restarting.
3. If `POSTGRES_PASSWORD` or connection string changed, update `.env` and restart:
   ```bash
   docker compose down && docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
   ```
4. If the postgres_data volume is corrupted, restore from backup (see `docs/backup-restore.md`).

---

### Scenario 4: Bitbucket Authentication Failures

**Problem**: Scans fail with authentication errors when connecting to Bitbucket.

**Symptoms**:
- Scans transition to `failed` status quickly (within seconds of starting)
- `docker compose logs worker --tail=100` shows `401 Unauthorized` or `403 Forbidden`
- API settings page shows Bitbucket configured but test connection fails

**Diagnosis**:
```bash
# Check worker logs for auth errors
docker compose logs worker --tail=100 | grep -iE "401|403|auth|bitbucket"

# Verify the PAT is set in the environment
docker compose exec api env | grep ARCHLENS_BITBUCKET_PAT
# Should NOT be empty; if it is, check .env

# Test the connection manually (replace values)
curl -u "<username>:<PAT>" \
  "https://bitbucket.example.com/rest/api/1.0/projects?limit=1"
```

**Resolution**:
1. If the PAT is expired, generate a new one in Bitbucket and update `.env`:
   ```bash
   # Edit .env, update ARCHLENS_BITBUCKET_PAT
   docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d api worker
   ```
2. If SSL verification fails (self-signed cert), set `ARCHLENS_BITBUCKET_VERIFY_SSL=false` in `.env` (⚠️ development only; use proper certs in production).
3. If the Bitbucket URL changed, update `ARCHLENS_BITBUCKET_BASE_URL` in `.env`.
4. Confirm SSRF protection is not blocking a legitimate private IP — see `core/security.py` for the allowlist logic.

---

### Scenario 5: High Memory Usage

**Problem**: A container is approaching or hitting its memory limit, causing OOM kills or degraded performance.

**Symptoms**:
- `docker stats` shows a service near its memory limit
- Container restarts unexpectedly (OOM kill shows in `docker compose logs`)
- Worker scans are slow or failing with out-of-memory errors during git clone

**Diagnosis**:
```bash
# Live resource usage
docker stats --no-stream

# Check for OOM kills in recent events
docker compose logs worker --tail=200 | grep -iE "killed|oom|memory"

# Check actual memory of postgres data
docker compose exec db psql -U archlens -d archlens \
  -c "SELECT pg_size_pretty(pg_database_size('archlens'));"
```

**Resolution**:
1. If worker is OOM due to large repo clones, increase its memory limit in `docker-compose.prod.yml`:
   ```yaml
   worker:
     deploy:
       resources:
         limits:
           memory: 4g
   ```
   Then: `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d worker`
2. If api is OOM, check for connection pool leaks in logs; increase limit if needed.
3. If db is OOM, tune `shared_buffers` via `command` override in the compose file:
   ```yaml
   db:
     command: postgres -c shared_buffers=256MB -c max_connections=100
   ```
4. If disk is a concern: run `docker system prune` to clean unused images/volumes.

---

### Scenario 6: Migration Failures

**Problem**: API container fails to start because `alembic upgrade head` exits with an error.

**Symptoms**:
- `docker compose ps` shows api as `(unhealthy)` or stopped
- `docker compose logs api` shows `alembic.exc.CommandError` or SQL errors during startup
- Worker never starts because it depends on api being healthy

**Diagnosis**:
```bash
# See the full migration error
docker compose logs api --tail=100 | grep -A20 "alembic"

# Check current migration state in the DB
docker compose exec db psql -U archlens -d archlens \
  -c "SELECT version_num FROM alembic_version;"

# List all migration heads
docker compose exec api alembic heads
```

**Resolution**:
1. If the migration fails due to a missing column/table (re-run after rollback), check for schema drift:
   ```bash
   docker compose exec api alembic current
   docker compose exec api alembic history --verbose
   ```
2. If migration state is inconsistent (e.g., partially applied), stamp to a known state:
   ```bash
   docker compose exec api alembic stamp <revision_id>
   docker compose exec api alembic upgrade head
   ```
3. If the database was restored from backup at an older schema, let `alembic upgrade head` run — it will apply forward migrations automatically.
4. **Never** run `alembic downgrade` in production without a tested restore plan.

---

### Scaling Guidance

#### Horizontal Worker Scaling

The worker is designed to be a single-instance coordinator. Multiple worker instances are NOT currently safe (no distributed locking on job claim). To scale scan throughput:

1. Increase the worker's CPU/memory limits in `docker-compose.prod.yml`
2. Consider running `--scale worker=1` (the default) until distributed job locking is implemented

#### Horizontal API Scaling

The API is stateless between requests (identity via token, no session state). To run multiple API replicas behind a load balancer:

1. Remove the `ports` mapping from the base compose file (use a reverse proxy instead)
2. Add to `docker-compose.prod.yml`:
   ```yaml
   api:
     deploy:
       replicas: 2
   ```
3. Add a reverse proxy service (nginx, Traefik, or Caddy) to route `/api/` to the api replicas and `/` to the web service
4. Note: The `web` service nginx config already proxies `/api/` to `api:8000` by service name — this works with Compose DNS round-robin

#### Log Analysis Patterns

```bash
# Last 100 errors across all services
docker compose logs --tail=500 2>&1 | grep -iE '"level":"error"|ERROR|CRITICAL'

# Slow API requests (>1000ms)
docker compose logs api --tail=1000 | python3 -c "
import sys, json
for line in sys.stdin:
    try:
        e = json.loads(line)
        if e.get('duration_ms', 0) > 1000:
            print(line.strip())
    except: pass
"

# Worker scan activity
docker compose logs worker --tail=500 | grep -iE "scan_id|repo|clone|analysis"

# Failed scans in last hour
docker compose exec db psql -U archlens -d archlens -c "
  SELECT id, project_key, repo_slug, status, error_message, started_at
  FROM scans
  WHERE status = 'failed' AND started_at > NOW() - INTERVAL '1 hour'
  ORDER BY started_at DESC;
"
```

---

## 7. Smoke Test Checklist

**File**: `docs/smoke-test-checklist.md`

This is a Phase 4 exit gate per §11. Every item must be executed and signed off before Phase 4 is declared complete.

**Target audience**: QA, a new developer, or an AI agent executing the full workflow for the first time.

**Prerequisite state**:
- All four services healthy: `docker compose ps` shows `(healthy)` for db, api, worker, web
- `.env` configured with real Bitbucket credentials (at least one accessible project/repo)
- A browser open to `http://localhost:3000`
- Terminal with `curl` and `jq` available
- `ARCHLENS_APP_TOKEN` value known (from `.env`)

---

### TC-01: API Health — Liveness

**Action**: `curl -s http://localhost:8000/api/v1/health/live | jq .`

**Expected**:
```json
{"status": "ok"}
```
**HTTP status**: 200  
**Pass criteria**: `status` field is `"ok"`; response time < 500ms

---

### TC-02: API Health — Readiness

**Action**: `curl -s http://localhost:8000/api/v1/health/ready | jq .`

**Expected**:
```json
{"status": "ok", "db": "ok", "worker": "ok"}
```
**HTTP status**: 200  
**Pass criteria**: All three fields show `"ok"`; if worker heartbeat is stale, this is a blocker — see runbook Scenario 1

---

### TC-03: Web UI Loads

**Action**: Navigate browser to `http://localhost:3000`

**Expected**: ArchLens UI loads; no JavaScript console errors; navigation menu visible

**Pass criteria**: No white screen, no `Uncaught Error`, network tab shows 200 for `index.html` and main JS bundle

---

### TC-04: Settings — Configure Bitbucket Connection

**Action**:
1. In UI, navigate to **Settings**
2. Enter Bitbucket Base URL, Username, and PAT
3. Click **Save** (or equivalent)

**API equivalent**:
```bash
curl -s -X PUT http://localhost:8000/api/v1/settings \
  -H "Authorization: Bearer $ARCHLENS_APP_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "bitbucket_base_url": "https://bitbucket.example.com",
    "bitbucket_username": "svc-archlens",
    "bitbucket_pat": "<PAT>"
  }' | jq .
```

**Expected**: 200 response; PAT is NOT returned in the response body (masked/omitted)  
**Pass criteria**: Settings saved without error; PAT field absent or masked in GET response

---

### TC-05: Settings — Verify Bitbucket PAT Masked on Read

**Action**:
```bash
curl -s http://localhost:8000/api/v1/settings \
  -H "Authorization: Bearer $ARCHLENS_APP_TOKEN" | jq .
```

**Expected**: Response includes `bitbucket_base_url` and `bitbucket_username` but `bitbucket_pat` is either absent, `null`, or a masked string like `"***"`  
**Pass criteria**: Raw PAT value is NOT present in the GET response body

---

### TC-06: Scan — Create a New Scan

**Action**:
1. In UI, navigate to **Scans** → **New Scan**
2. Select a Bitbucket project with at least 2 repositories
3. Click **Start Scan**

**API equivalent**:
```bash
SCAN_ID=$(curl -s -X POST http://localhost:8000/api/v1/scans \
  -H "Authorization: Bearer $ARCHLENS_APP_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"project_key": "<PROJECT_KEY>"}' | jq -r '.id')
echo "Scan ID: $SCAN_ID"
```

**Expected**: Scan created with status `queued` or `running`; scan ID returned  
**Pass criteria**: HTTP 201 (or 200); `id` field present; no immediate error

---

### TC-07: Scan — Monitor Scan Progress

**Action**: Poll scan status until completion (allow up to 10 minutes for a small project):

```bash
# Poll every 15 seconds
watch -n 15 "curl -s http://localhost:8000/api/v1/scans/$SCAN_ID \
  -H 'Authorization: Bearer $ARCHLENS_APP_TOKEN' | jq '{status, progress, repos_total, repos_completed}'"
```

**Or via SSE** (verify SSE stream is working):
```bash
curl -N -H "Authorization: Bearer $ARCHLENS_APP_TOKEN" \
  "http://localhost:8000/api/v1/scans/$SCAN_ID/events"
# Should see: data: {"type": "progress", ...} events
```

**Expected**: Scan progresses through `queued` → `running` → `completed`; no stuck in `running` > 10 min  
**Pass criteria**: Final status is `completed`; `repos_completed` == `repos_total`

---

### TC-08: Graph — View Architecture Graph

**Action**:
1. After scan completes, navigate to **Graph** in the UI
2. Confirm nodes (services) and edges (dependencies) are rendered
3. Click on a node to inspect its details panel

**API equivalent**:
```bash
curl -s http://localhost:8000/api/v1/graph \
  -H "Authorization: Bearer $ARCHLENS_APP_TOKEN" | jq '{nodes: (.nodes | length), edges: (.edges | length)}'
```

**Expected**: Graph renders with >0 nodes and >0 edges; node detail panel shows service name, repository, and evidence  
**Pass criteria**: Graph load time < 3 seconds (check Network tab); no render errors

---

### TC-09: Edge Curation — Confirm an Edge

**Action**:
1. In the Graph view, click an edge (dependency arrow)
2. In the edge detail panel, click **Confirm** (accept edge)
3. Verify the edge state changes to confirmed/accepted

**API equivalent** (get an edge ID first from TC-08 response):
```bash
# List edges
EDGE_ID=$(curl -s http://localhost:8000/api/v1/graph \
  -H "Authorization: Bearer $ARCHLENS_APP_TOKEN" | jq -r '.edges[0].id')

# Confirm the edge
curl -s -X PATCH "http://localhost:8000/api/v1/edges/$EDGE_ID" \
  -H "Authorization: Bearer $ARCHLENS_APP_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"curation_status": "confirmed"}' | jq .
```

**Expected**: Edge status updates to `confirmed`; UI reflects the change without page reload  
**Pass criteria**: Confirmation completes in ≤ 2 UI interactions (§14 UX requirement); HTTP 200; `curation_status` is `"confirmed"` in response

---

### TC-10: Edge Curation — Reject an Edge

**Action**:
1. Click a different edge in the Graph view
2. Click **Reject** (false positive)
3. Confirm edge is visually removed or marked as rejected

**API equivalent**:
```bash
EDGE_ID_2=$(curl -s http://localhost:8000/api/v1/graph \
  -H "Authorization: Bearer $ARCHLENS_APP_TOKEN" | jq -r '.edges[1].id')

curl -s -X PATCH "http://localhost:8000/api/v1/edges/$EDGE_ID_2" \
  -H "Authorization: Bearer $ARCHLENS_APP_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"curation_status": "rejected"}' | jq .
```

**Expected**: Edge marked rejected; UI hides or visually distinguishes rejected edge  
**Pass criteria**: ≤ 2 clicks; HTTP 200; `curation_status` is `"rejected"` in response

---

### TC-11: Export — CSV Export

**Action**:
1. In the Graph view, click **Export** → **CSV**
2. Verify the file downloads

**API equivalent**:
```bash
curl -s http://localhost:8000/api/v1/graph/export?format=csv \
  -H "Authorization: Bearer $ARCHLENS_APP_TOKEN" \
  -o archlens-graph.csv
head -5 archlens-graph.csv
```

**Expected**: CSV file downloads; first row is a header; subsequent rows contain edge data (source, target, type, curation_status)  
**Pass criteria**: File is non-empty; parseable as CSV; contains at least the confirmed edge from TC-09

---

### TC-12: Export — JSON Export

**Action**:
```bash
curl -s "http://localhost:8000/api/v1/graph/export?format=json" \
  -H "Authorization: Bearer $ARCHLENS_APP_TOKEN" | jq '{nodes: (.nodes | length), edges: (.edges | length)}'
```

**Expected**: JSON structure with `nodes` and `edges` arrays; curation status reflected in edge data  
**Pass criteria**: HTTP 200; valid JSON; `nodes` count matches TC-08; curated edges have correct `curation_status` values

---

### Sign-Off Section

| Test Case | Pass / Fail | Notes | Executed By | Date |
|---|---|---|---|---|
| TC-01: API Health — Liveness | | | | |
| TC-02: API Health — Readiness | | | | |
| TC-03: Web UI Loads | | | | |
| TC-04: Settings — Configure Bitbucket | | | | |
| TC-05: Settings — PAT Masked on Read | | | | |
| TC-06: Scan — Create New Scan | | | | |
| TC-07: Scan — Monitor Progress | | | | |
| TC-08: Graph — View Architecture Graph | | | | |
| TC-09: Edge Curation — Confirm | | | | |
| TC-10: Edge Curation — Reject | | | | |
| TC-11: Export — CSV | | | | |
| TC-12: Export — JSON | | | | |

**Phase 4 Exit Gate**: All 12 test cases must show **Pass** before Phase 4 is declared complete.

**Overall Result**: [ ] PASS — all items green  /  [ ] FAIL — see notes above

**Sign-off**: __________________________________ Date: ______________

---

## 8. File Inventory

| File | Action | Risk | Notes |
|---|---|---|---|
| `docker-compose.yml` | **Modify** | 🟢 Low | Add healthcheck to `web` service only; existing services unchanged |
| `docker-compose.prod.yml` | **Create** | 🟢 Low | New file; not used by default; no existing behavior affected |
| `docs/deployment.md` | **Create** | 🟢 Low | Documentation only; no code impact |
| `docs/backup-restore.md` | **Create** | 🟢 Low | Documentation only; backup script is non-destructive read-only pg_dump |
| `docs/runbook.md` | **Create** | 🟢 Low | Documentation only |
| `docs/smoke-test-checklist.md` | **Create** | 🟢 Low | Documentation only; Phase 4 exit gate |
| `scripts/archlens-backup.sh` | **Create** | 🟢 Low | Shell script; referenced in backup-restore.md |

**Total risk**: All changes are additive. The single modification to `docker-compose.yml` (web healthcheck) is a net improvement — it does not change the service's behavior, only adds observability.

---

## 9. Verification Checklist

After implementing all deliverables, verify each item:

| # | Verification Step | Command / Action |
|---|---|---|
| 1 | `docker-compose.yml` parses correctly | `docker compose config` — no errors |
| 2 | `docker-compose.prod.yml` parses correctly | `docker compose -f docker-compose.yml -f docker-compose.prod.yml config` — no errors |
| 3 | Web healthcheck works | `docker compose up -d web && docker compose ps` — web shows `(healthy)` |
| 4 | All 4 services healthy with prod overlay | `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d && docker compose ps` |
| 5 | Resource limits applied | `docker inspect archlens-worker-1 | jq '.[0].HostConfig.Memory'` — non-zero |
| 6 | Log rotation applied | `docker inspect archlens-api-1 | jq '.[0].HostConfig.LogConfig'` — shows `json-file` + options |
| 7 | Restart policy applied | `docker inspect archlens-api-1 | jq '.[0].HostConfig.RestartPolicy'` — shows `unless-stopped` |
| 8 | Smoke test checklist complete | All 12 TC rows show **Pass** in sign-off table |
| 9 | Backup script is executable | `ls -la scripts/archlens-backup.sh` — shows `-rwxr-xr-x` |
| 10 | Backup/restore cycle tested | Run backup script, perform restore to clean DB, verify data present |
| 11 | Docs render correctly | Open each `.md` file in a Markdown viewer; check code blocks and tables |

---

## 10. Gotchas & Warnings

### `docker compose` vs `docker-compose`

This project requires **Docker Compose v2** (`docker compose` as a plugin, not standalone `docker-compose`). The production overlay command is:

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

Not:

```bash
docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d  # ❌ v1 — not supported
```

---

### Migration Runs on Every API Startup

The API container always runs `alembic upgrade head` before starting the server. This is intentional and safe because Alembic is idempotent on an up-to-date schema. However:

- **Never run two API containers simultaneously with different migration states** — the second container may race the first.
- **Do not override the command** in `docker-compose.prod.yml` unless you understand the implications for migrations.

---

### `docker-compose.prod.yml` Is Not a Standalone File

The prod overlay requires the base file:

```bash
# ❌ Wrong — will fail or use only prod overrides without base config
docker compose -f docker-compose.prod.yml up

# ✅ Correct
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

Consider aliasing this in a `Makefile` or wrapper script.

---

### ARCHLENS_SETTINGS_ENCRYPTION_KEY Cannot Be Rotated Without Data Migration

If you change the encryption key, all stored Bitbucket credentials become unreadable. There is currently no key rotation utility. Steps if rotation is required:

1. Read all settings, decrypt with old key (application code or custom script)
2. Re-encrypt with new key
3. Write back to DB
4. Update `.env` with new key
5. Restart api and worker

---

### repo_work Volume Is NOT Backed Up

The `repo_work` Docker volume contains ephemeral git clone data. It is intentionally excluded from backup procedures:

- It is recreated automatically on next scan
- It should never contain data that cannot be re-fetched from Bitbucket
- Backing it up would waste space and potentially capture sensitive repo contents

---

### Web Service Healthcheck Curl Dependency

The web healthcheck uses `curl`, which is available in `nginx:1.27-alpine` base images. If the base image changes to one without `curl`, the healthcheck will fail silently (the CMD will error). Verify with:

```bash
docker compose exec web which curl
```

Alternative if curl is unavailable:

```yaml
test: ["CMD-SHELL", "wget -q --spider http://localhost:8080/ || exit 1"]
```

---

### Smoke Test Requires Real Bitbucket Access

TC-06 through TC-12 require a Bitbucket instance with real repositories. The smoke test cannot be executed with mock data. For CI purposes, the Docker Compose smoke test in Stream C (CI Hardening) covers service health (TC-01, TC-02, TC-03) only. The full workflow smoke test (TC-04 through TC-12) must be executed manually by a human or agent with real credentials.

---

### Log Retention on Low-Disk Hosts

The `json-file` log driver with `max-file: "10"` and `max-size: "200m"` can consume up to 2 GB for the worker alone. On hosts with limited disk:

- Reduce `max-file` to `"5"` and `max-size` to `"50m"` for non-critical services
- Monitor disk usage: `df -h` and `docker system df`
- Consider shipping logs to a centralized system (ELK, Loki) before reducing local retention

---

*End of Phase 4 Stream D implementation plan.*
