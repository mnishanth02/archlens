# ArchLens Operations Runbook

## Table of Contents

1. [Scenario 1: Worker Heartbeat Stale](#scenario-1-worker-heartbeat-stale)
2. [Scenario 2: Scan Stuck in Running](#scenario-2-scan-stuck-in-running)
3. [Scenario 3: Database Connection Failures](#scenario-3-database-connection-failures)
4. [Scenario 4: Bitbucket Authentication Failures](#scenario-4-bitbucket-authentication-failures)
5. [Scenario 5: High Memory Usage](#scenario-5-high-memory-usage)
6. [Scenario 6: Migration Failures](#scenario-6-migration-failures)
7. [Scaling Guidance](#scaling-guidance)
8. [Log Analysis Patterns](#log-analysis-patterns)

---

## Scenario 1: Worker Heartbeat Stale

### Problem

The `/api/v1/health/ready` endpoint reports the worker as unhealthy or `stale`.

### Symptoms

- `GET /api/v1/health/ready` returns `{"status": "degraded", "checks": {"worker": {"status": "stale", ...}}}` or `"missing"`.
- The UI shows a warning banner about the worker being unavailable.
- New scans queue but never start running.

### Diagnosis

**Check the API readiness response:**

```bash
curl -s http://localhost:8000/api/v1/health/ready | jq .
```

Healthy response: `{"status": "ok", "checks": {"database": "ok", "worker": {"status": "ok", ...}}}`.

Degraded responses: `checks.worker.status` will be `"stale"` (heartbeat too old) or `"missing"` (no heartbeat row found).

**Check the heartbeat timestamp directly in the database:**

```sql
SELECT value->>'timestamp' FROM app_settings WHERE key = 'worker_heartbeat';
```

Run via Docker:

```bash
docker compose exec -T db psql \
  --username=archlens --dbname=archlens --no-password \
  -c "SELECT value->>'timestamp' FROM app_settings WHERE key = 'worker_heartbeat';"
```

If this returns NULL or a timestamp older than `ARCHLENS_READY_HEARTBEAT_TTL_SEC` (default: 90s),
the worker has not updated its heartbeat recently.

**Check worker container health:**

```bash
docker compose ps worker
docker compose logs --tail=50 worker
```

Look for: crash loops, OOM kills, connectivity errors, Python exceptions.

### Resolution

**If the worker container is restarting:**

```bash
# Inspect the last error
docker compose logs --tail=100 worker

# Restart the worker
docker compose restart worker

# Watch logs until it stabilises
docker compose logs -f worker
```

**If the worker container is running but heartbeat is stale:**

```bash
# The worker process may be stuck on a long-running scan operation.
# Check for active scan jobs:
docker compose exec -T db psql \
  --username=archlens --dbname=archlens --no-password \
  -c "SELECT id, status, created_at, NOW() - updated_at AS stale_for FROM scan_jobs WHERE status = 'running';"

# If no scans are running, force-restart the worker:
docker compose restart worker
```

**If the problem persists after restart**, check for OOM kills:

```bash
docker inspect $(docker compose ps -q worker) | jq '.[0].State'
# Look for "OOMKilled": true
```

If OOM killed, increase the worker memory limit in `docker-compose.prod.yml`.

---

## Scenario 2: Scan Stuck in Running

### Problem

A scan job has been in `running` status for an unexpectedly long time and shows no progress.

### Symptoms

- `GET /api/v1/scans/{id}` returns `"status": "running"` for more than expected duration.
- `scanned` count is not incrementing over time.
- Worker logs show no recent activity for the scan.

### Diagnosis

**Identify stuck scans:**

```sql
SELECT id, status, created_at, NOW() - created_at AS elapsed
FROM scan_jobs
WHERE status = 'running';
```

Run via Docker:

```bash
docker compose exec -T db psql \
  --username=archlens --dbname=archlens --no-password \
  -c "SELECT id, status, total_repos, scanned, failed, created_at, NOW() - created_at AS elapsed FROM scan_jobs WHERE status = 'running' ORDER BY created_at;"
```

**Check per-repo progress for the stuck scan:**

```bash
docker compose exec -T db psql \
  --username=archlens --dbname=archlens --no-password \
  -c "SELECT repo_slug, status, retries, error_msg, updated_at FROM scan_repo_status WHERE scan_job_id = '<SCAN_ID>' ORDER BY status, updated_at DESC LIMIT 30;"
```

**Check error_log on the scan job:**

```sql
SELECT id, error_log FROM scan_jobs WHERE id = '<SCAN_ID>';
```

```bash
docker compose exec -T db psql \
  --username=archlens --dbname=archlens --no-password \
  -c "SELECT id, jsonb_array_length(error_log) AS error_count, error_log FROM scan_jobs WHERE id = '<SCAN_ID>';"
```

**Check worker logs for the scan:**

```bash
docker compose logs --tail=200 worker | grep '<SCAN_ID>'
```

### Resolution

**If the worker process died mid-scan** (container restarted while scan was running):

The scan will remain in `running` status with no worker processing it. Force it to `failed` so
it can be retried:

```bash
docker compose exec -T db psql \
  --username=archlens --dbname=archlens --no-password \
  -c "UPDATE scan_jobs SET status = 'failed', updated_at = NOW() WHERE id = '<SCAN_ID>' AND status = 'running';"
```

Then retry via the API:

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/token \
  -H 'Content-Type: application/json' \
  -d '{"token": "<ARCHLENS_APP_TOKEN>"}' | jq -r .access_token)

curl -s -X POST http://localhost:8000/api/v1/scans/<SCAN_ID>/retry \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"mode": "failed_only"}'
```

**If the scan is genuinely slow** (large number of repos), check progress:

```bash
# Expected: scanned + failed should be incrementing
watch -n 10 'curl -s http://localhost:8000/api/v1/scans/<SCAN_ID> \
  -H "Authorization: Bearer $TOKEN" | jq "{status, total_repos, scanned, failed}"'
```

**Timeout guidance**: A repo scan typically takes 30–120 seconds per repo depending on size.
A 50-repo scan should complete within 60–90 minutes.

---

## Scenario 3: Database Connection Failures

### Problem

The API or worker cannot connect to PostgreSQL.

### Symptoms

- `GET /api/v1/health/live` returns 200 but `/health/ready` fails.
- API logs: `sqlalchemy.exc.OperationalError: could not connect to server`.
- Worker logs: connection refused or timeout errors.
- API container exits during startup.

### Diagnosis

**Check DB container health:**

```bash
docker compose ps db
docker compose logs --tail=50 db
```

The `db` service healthcheck runs `pg_isready -U archlens -d archlens`. If the container
shows `(unhealthy)`, PostgreSQL is not accepting connections.

**Test connection manually:**

```bash
docker compose exec -T db pg_isready -U archlens -d archlens
```

**Check available disk space** (PostgreSQL stops accepting writes if disk is full):

```bash
df -h
# Check the volume mount point for postgres_data
docker system df -v | grep postgres_data
```

**Check max_connections:**

```bash
docker compose exec -T db psql \
  --username=archlens --dbname=archlens --no-password \
  -c "SELECT count(*) AS active_connections, max_conn FROM pg_stat_activity, (SELECT setting::int AS max_conn FROM pg_settings WHERE name = 'max_connections') mc;"
```

### Resolution

**If disk is full:**

```bash
# Prune unused Docker images and volumes
docker system prune -f
# If still full, move the postgres_data volume to a larger disk
```

**If PostgreSQL crashed:**

```bash
docker compose restart db
# Wait for healthy status
docker compose ps db
```

**If connection pool is exhausted:**

The API uses SQLAlchemy's async connection pool. Check the API logs for "QueuePool limit" errors.
Restart the API to reset connections:

```bash
docker compose restart api
```

**If DNS resolution fails** (API can't resolve `db` hostname):

```bash
# Check that all services are on the same compose network
docker compose ps
docker network inspect archlens_default
```

Recreate the network if needed:

```bash
docker compose down
docker compose up -d
```

---

## Scenario 4: Bitbucket Authentication Failures

### Problem

The worker cannot authenticate with Bitbucket Data Center when scanning repositories.

### Symptoms

- Scan jobs fail quickly with all repos in `failed` status.
- Worker logs: `401 Unauthorized` or `403 Forbidden` from Bitbucket API.
- `GET /api/v1/settings/bitbucket/test` returns an error.

### Diagnosis

**Test the Bitbucket connection via API:**

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/token \
  -H 'Content-Type: application/json' \
  -d '{"token": "<ARCHLENS_APP_TOKEN>"}' | jq -r .access_token)

curl -s -X POST http://localhost:8000/api/v1/settings/bitbucket/test \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{}' | jq .
```

**Check the current settings (PAT will be masked):**

```bash
curl -s http://localhost:8000/api/v1/settings/bitbucket \
  -H "Authorization: Bearer $TOKEN" | jq .
```

**Check scan error logs:**

```bash
docker compose exec -T db psql \
  --username=archlens --dbname=archlens --no-password \
  -c "SELECT id, error_log FROM scan_jobs ORDER BY created_at DESC LIMIT 5;"
```

**Check worker logs for auth errors:**

```bash
docker compose logs --tail=100 worker | grep -i "401\|403\|unauthorized\|forbidden"
```

### Resolution

**If the PAT has expired or been revoked:**

Update the settings via the API or UI:

```bash
curl -s -X PUT http://localhost:8000/api/v1/settings/bitbucket \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{
    "base_url": "https://bitbucket.example.com",
    "username": "svc-archlens",
    "pat": "<NEW_PAT>",
    "verify_ssl": true
  }' | jq .
```

**If SSL verification is failing** (self-signed cert):

```bash
curl -s -X PUT http://localhost:8000/api/v1/settings/bitbucket \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"base_url": "...", "username": "...", "pat": "...", "verify_ssl": false}' | jq .
```

> Only disable SSL verification in trusted internal network environments.

**If the Bitbucket server is unreachable from inside Docker:**

```bash
# Test connectivity from inside the worker container
docker compose exec worker curl -v https://<bitbucket-host>/rest/api/1.0/application-properties
```

Check firewall rules and DNS resolution inside the container.

---

## Scenario 5: High Memory Usage

### Problem

One or more containers are consuming excessive memory, potentially causing OOM kills or host
memory pressure.

### Symptoms

- `docker stats` shows high memory usage.
- Container restarts with `OOMKilled` in `docker inspect` output.
- Host system becomes sluggish.

### Diagnosis

**Live resource usage:**

```bash
docker stats --no-stream
```

**Check for OOM kills:**

```bash
for svc in db api worker web; do
  echo "=== $svc ==="
  docker inspect $(docker compose ps -q $svc) 2>/dev/null | \
    jq '.[0].State | {Status, OOMKilled, ExitCode}'
done
```

**Check worker memory for large repo clones:**

```bash
docker compose logs --tail=50 worker | grep -i "memory\|oom\|killed"
```

The worker clones repositories to disk before analysis. A very large repository (> 1 GB)
can temporarily spike memory.

### Resolution

**If the worker is OOM killed on large repos:**

Increase the worker memory limit in `docker-compose.prod.yml`:

```yaml
worker:
  deploy:
    resources:
      limits:
        memory: 4g  # increase from 2g
```

Apply the change:

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d worker
```

**If PostgreSQL is consuming high memory:**

PostgreSQL uses shared buffers. The default is 128 MB. Check the current setting:

```bash
docker compose exec -T db psql \
  --username=archlens --dbname=archlens --no-password \
  -c "SHOW shared_buffers;"
```

You can tune this by adding PostgreSQL environment variables to the `db` service, or by
mounting a custom `postgresql.conf`.

**If memory is leaking in the API:**

Restart the API container:

```bash
docker compose restart api
```

Check for Python memory leak indicators in logs:

```bash
docker compose logs api | grep -i "memory\|oom"
```

---

## Scenario 6: Migration Failures

### Problem

Alembic migrations fail during API startup, preventing the API from starting.

### Symptoms

- API container exits immediately with a non-zero exit code.
- API logs: `alembic.util.exc.CommandError` or `psycopg2.errors` during startup.
- `docker compose ps api` shows `Exited (1)`.

### Diagnosis

**Check API startup logs:**

```bash
docker compose logs api | head -100
```

**Check Alembic version state in the database:**

```bash
docker compose exec -T db psql \
  --username=archlens --dbname=archlens --no-password \
  -c "SELECT version_num FROM alembic_version;"
```

**List all applied migration versions:**

```bash
docker compose exec -T db psql \
  --username=archlens --dbname=archlens --no-password \
  -c "SELECT version_num FROM alembic_version;"
```

Compare against the migration files in `apps/api/src/archlens/db/migrations/versions/`.

### Resolution

**If the database is missing (fresh deployment failure):**

Ensure the `db` service is healthy before the API starts:

```bash
docker compose up -d db
docker compose ps db  # Wait for "healthy"
docker compose up -d api worker web
```

**If a migration partially applied and left the schema in a bad state:**

> ⚠️ Only do this if you understand the migration that failed.

```bash
# Check current Alembic head
docker compose exec api alembic --config apps/api/alembic.ini current

# Downgrade one revision
docker compose exec api alembic --config apps/api/alembic.ini downgrade -1

# Fix the migration file if needed, then upgrade again
docker compose exec api alembic --config apps/api/alembic.ini upgrade head
```

**If the schema is irrecoverably broken**, restore from the most recent backup:
→ See [`docs/backup-restore.md`](backup-restore.md#restore-procedure)

---

## Scaling Guidance

### Horizontal Worker Scaling

The worker processes scan jobs from the `scan_jobs` table. Multiple worker instances can run
concurrently — they use row-level locking to claim jobs safely.

```yaml
# docker-compose.prod.yml override
worker:
  deploy:
    replicas: 2  # Run 2 worker instances
```

> **Note**: Docker Compose does not support `replicas` in the same way as Docker Swarm.
> For true horizontal scaling, use Docker Swarm or Kubernetes, or start multiple Compose
> stacks pointing at the same database.

**Alternative: manual second worker**:

```bash
docker compose up -d --scale worker=2
```

Monitor worker throughput:

```bash
# Repos scanned per minute
watch -n 30 'docker compose exec -T db psql \
  --username=archlens --dbname=archlens --no-password \
  -c "SELECT count(*) FROM scan_repo_status WHERE status = '"'"'succeeded'"'"' AND updated_at > NOW() - INTERVAL '"'"'1 minute'"'"';"'
```

### Horizontal API Scaling

The FastAPI application is stateless. Multiple API instances can run behind a load balancer.

```bash
docker compose up -d --scale api=2
```

> Port `8000` conflicts if scaling on a single host with a port binding. Use a reverse proxy
> (nginx, Traefik) to load balance across instances. Update the nginx `proxy_pass` in
> `infra/docker/nginx.conf` to point to the load balancer upstream.

---

## Log Analysis Patterns

### Find all errors in the last hour

```bash
docker compose logs --since=1h api worker | grep -i "error\|exception\|traceback"
```

### Find slow API requests (> 2 seconds)

```bash
docker compose logs api | grep -E '"duration":\s*[2-9][0-9]{3,}'
```

### Count scan failures by error type

```bash
docker compose exec -T db psql \
  --username=archlens --dbname=archlens --no-password \
  -c "SELECT error_msg, count(*) FROM scan_repo_status WHERE status = 'failed' GROUP BY error_msg ORDER BY count DESC LIMIT 20;"
```

### Find repos that have never succeeded

```bash
docker compose exec -T db psql \
  --username=archlens --dbname=archlens --no-password \
  -c "
SELECT project_key, repo_slug, max(retries) AS max_retries, max(updated_at) AS last_attempt
FROM scan_repo_status
WHERE status = 'failed'
  AND (project_key, repo_slug) NOT IN (
    SELECT project_key, repo_slug FROM scan_repo_status WHERE status = 'succeeded'
  )
GROUP BY project_key, repo_slug
ORDER BY last_attempt DESC
LIMIT 20;"
```

### Count nodes and edges in the graph

```bash
docker compose exec -T db psql \
  --username=archlens --dbname=archlens --no-password \
  -c "
SELECT
  (SELECT count(*) FROM nodes) AS total_nodes,
  (SELECT count(*) FROM edges) AS total_edges,
  (SELECT count(*) FROM edges WHERE status = 'confirmed') AS confirmed_edges,
  (SELECT count(*) FROM edges WHERE status = 'rejected') AS rejected_edges;"
```

### Watch scan progress in real time

```bash
docker compose exec -T db psql \
  --username=archlens --dbname=archlens --no-password \
  -c "
SELECT id, status, total_repos, scanned, failed,
       ROUND(100.0 * scanned / NULLIF(total_repos, 0), 1) AS pct_done,
       NOW() - created_at AS elapsed
FROM scan_jobs
WHERE status IN ('queued', 'running')
ORDER BY created_at DESC;"
```
