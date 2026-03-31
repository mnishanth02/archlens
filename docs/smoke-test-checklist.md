# ArchLens Smoke Test Checklist

**Purpose**: Verify a fresh (or upgraded) ArchLens deployment end-to-end before handing to users.

**Scope**: All test cases require the full stack to be running:
`db`, `api`, `worker`, and `web` services.

**Auth note**: Most API endpoints require a Bearer token. Obtain it once and reuse it for all
subsequent tests (steps below include the auth exchange as TC-00).

**Variables used throughout**:

```bash
BASE_URL="http://localhost:8000"   # API
WEB_URL="http://localhost:3000"    # Web UI
APP_TOKEN="<your-ARCHLENS_APP_TOKEN-from-.env>"
```

---

## Pre-flight: Obtain Auth Token (TC-00)

```bash
TOKEN=$(curl -s -X POST "${BASE_URL}/api/v1/auth/token" \
  -H 'Content-Type: application/json' \
  -d "{\"token\": \"${APP_TOKEN}\"}" | jq -r .access_token)

echo "TOKEN=${TOKEN}"
```

**Expected**: `TOKEN` is a non-empty bearer token string (the API echoes back the provided app token as the `access_token`).

---

## TC-01 — API Liveness

| | |
|---|---|
| **Endpoint** | `GET /api/v1/health/live` |
| **Auth** | None required |
| **Purpose** | Confirms the API process is alive and the HTTP server is responding |

```bash
curl -s "${BASE_URL}/api/v1/health/live" | jq .
```

**Expected response** (`200 OK`):

```json
{"status": "ok"}
```

**Pass criteria**: HTTP 200, `status == "ok"`.

---

## TC-02 — API Readiness

| | |
|---|---|
| **Endpoint** | `GET /api/v1/health/ready` |
| **Auth** | None required |
| **Purpose** | Confirms DB connectivity and worker heartbeat are healthy |

```bash
curl -s "${BASE_URL}/api/v1/health/ready" | jq .
```

**Expected response** (`200 OK`):

```json
{
  "status": "ok",
  "checks": {
    "database": "ok",
    "worker": {
      "status": "ok",
      "observed_at": "<ISO-timestamp>",
      "stale_after_seconds": 90
    }
  }
}
```

**Pass criteria**: HTTP 200, `status == "ok"`, `checks.database == "ok"`, `checks.worker.status == "ok"`.

> **Note**: On first deployment the worker may take up to 90 seconds to post its first heartbeat.
> If `status == "degraded"` and `checks.worker.status` is `"missing"` or `"stale"` immediately
> after startup, wait and retry.

---

## TC-03 — Web UI Accessible

| | |
|---|---|
| **URL** | `GET http://localhost:3000/` |
| **Auth** | None required |
| **Purpose** | Confirms nginx is serving the React SPA |

```bash
curl -s -o /dev/null -w "HTTP %{http_code}\n" "${WEB_URL}/"
```

**Expected**: `HTTP 200`.

**Manual check**: Open `http://localhost:3000/` in a browser. The ArchLens UI should load without
a blank screen or console errors.

**Pass criteria**: HTTP 200, UI renders.

---

## TC-04 — Configure Bitbucket Settings

| | |
|---|---|
| **Endpoint** | `PUT /api/v1/settings/bitbucket` |
| **Auth** | Bearer token required |
| **Purpose** | Stores Bitbucket Data Center credentials for scanning |

```bash
curl -s -X PUT "${BASE_URL}/api/v1/settings/bitbucket" \
  -H "Authorization: Bearer ${TOKEN}" \
  -H 'Content-Type: application/json' \
  -d '{
    "base_url": "https://bitbucket.example.com",
    "username": "svc-archlens",
    "pat": "REPLACE_WITH_REAL_PAT",
    "verify_ssl": true
  }' | jq .
```

**Expected response** (`200 OK`):

```json
{
  "base_url": "https://bitbucket.example.com",
  "username": "svc-archlens",
  "verify_ssl": true,
  "pat_masked": "****"
}
```

**Pass criteria**: HTTP 200, `pat_masked` present (PAT is not returned in plaintext), `base_url`
and `username` match what was sent.

---

## TC-05 — Verify Settings Masked

| | |
|---|---|
| **Endpoint** | `GET /api/v1/settings/bitbucket` |
| **Auth** | Bearer token required |
| **Purpose** | Confirms the PAT is masked in read responses (never returned in plaintext) |

```bash
curl -s "${BASE_URL}/api/v1/settings/bitbucket" \
  -H "Authorization: Bearer ${TOKEN}" | jq .
```

**Expected response** (`200 OK`):

```json
{
  "base_url": "https://bitbucket.example.com",
  "username": "svc-archlens",
  "verify_ssl": true,
  "pat_masked": "****"
}
```

**Pass criteria**: HTTP 200, `pat_masked` field is present and contains `****`, **no `pat` field**
in the response body.

---

## TC-06 — Browse Bitbucket Projects

| | |
|---|---|
| **Endpoint** | `GET /api/v1/bitbucket/projects` |
| **Auth** | Bearer token required |
| **Purpose** | Confirms the API can connect to Bitbucket and list projects using stored credentials |

```bash
curl -s "${BASE_URL}/api/v1/bitbucket/projects" \
  -H "Authorization: Bearer ${TOKEN}" | jq '{total: .total, count: (.items | length), first: .items[0].key}'
```

**Expected response** (`200 OK`):

```json
{
  "total": <N>,
  "count": <M>,
  "first": "<PROJECT_KEY>"
}
```

**Pass criteria**: HTTP 200, `items` array is non-empty, project keys are visible.

> **Prerequisite**: TC-04 must pass first. If Bitbucket is unreachable from the Docker network,
> this test will fail with a 502 or connection error.

---

## TC-07 — Create and Monitor Scan

| | |
|---|---|
| **Endpoints** | `POST /api/v1/scans` → `GET /api/v1/scans/{id}` |
| **Auth** | Bearer token required |
| **Purpose** | End-to-end scan: create a scan job, poll until completion |

**Step 1 — Create the scan:**

```bash
SCAN=$(curl -s -X POST "${BASE_URL}/api/v1/scans" \
  -H "Authorization: Bearer ${TOKEN}" \
  -H 'Content-Type: application/json' \
  -d '{
    "name": "smoke-test-scan",
    "project_keys": ["<YOUR_PROJECT_KEY>"]
  }')

echo "$SCAN" | jq .
SCAN_ID=$(echo "$SCAN" | jq -r .id)
echo "SCAN_ID=${SCAN_ID}"
```

**Expected**: HTTP 201, `id` field present, `status == "queued"`.

**Step 2 — Poll until completed:**

```bash
# Poll every 15 seconds (scans can take minutes for real repos)
while true; do
  STATUS=$(curl -s "${BASE_URL}/api/v1/scans/${SCAN_ID}" \
    -H "Authorization: Bearer ${TOKEN}" | jq -r .status)
  echo "$(date -u +%H:%M:%S) status=${STATUS}"
  [[ "$STATUS" == "succeeded" || "$STATUS" == "failed" || "$STATUS" == "partial" ]] && break
  sleep 15
done
```

**Expected final response fields**:

```json
{
  "id": "<SCAN_ID>",
  "status": "succeeded",
  "total_repos": <N>,
  "scanned": <N>,
  "failed": 0,
  "error_log": []
}
```

**Pass criteria**: Final `status` is `succeeded`. `scanned == total_repos`. `failed == 0`.

> Status values: `queued` → `running` → `succeeded` | `partial` | `failed`

---

## TC-08 — Query Graph

| | |
|---|---|
| **Endpoints** | `GET /api/v1/nodes` → `GET /api/v1/graph` |
| **Auth** | Bearer token required |
| **Purpose** | Confirms nodes were discovered and the graph traversal query works |

**Step 1 — Get a root node ID:**

```bash
NODE_RESP=$(curl -s "${BASE_URL}/api/v1/nodes?page_size=1" \
  -H "Authorization: Bearer ${TOKEN}")

echo "$NODE_RESP" | jq '{total: .total, first_node: .items[0]}'
ROOT_NODE_ID=$(echo "$NODE_RESP" | jq -r '.items[0].id')
echo "ROOT_NODE_ID=${ROOT_NODE_ID}"
```

**Expected**: HTTP 200, `total > 0`, `items[0].id` is a non-empty string.

**Step 2 — Query the subgraph:**

```bash
curl -s "${BASE_URL}/api/v1/graph?root_node_id=${ROOT_NODE_ID}&depth=2" \
  -H "Authorization: Bearer ${TOKEN}" | \
  jq '{nodes: (.nodes | length), edges: (.edges | length), truncated}'
```

**Expected response**:

```json
{
  "nodes": <N>,
  "edges": <M>,
  "truncated": false
}
```

**Pass criteria**: HTTP 200, `nodes >= 1`, response contains `nodes` and `edges` arrays.

---

## TC-09 — Curate an Edge

| | |
|---|---|
| **Endpoints** | `GET /api/v1/edges` → `PATCH /api/v1/edges/{id}` |
| **Auth** | Bearer token required |
| **Purpose** | Confirms edge curation (confirming/rejecting discovered edges) works |

**Step 1 — Get an edge to curate:**

```bash
EDGE_RESP=$(curl -s "${BASE_URL}/api/v1/edges?page_size=1" \
  -H "Authorization: Bearer ${TOKEN}")

echo "$EDGE_RESP" | jq '.items[0] | {id, type, status, confidence}'
EDGE_ID=$(echo "$EDGE_RESP" | jq -r '.items[0].id')
echo "EDGE_ID=${EDGE_ID}"
```

**Step 2 — Curate the edge as confirmed:**

```bash
curl -s -X PATCH "${BASE_URL}/api/v1/edges/${EDGE_ID}" \
  -H "Authorization: Bearer ${TOKEN}" \
  -H 'Content-Type: application/json' \
  -d '{"status": "confirmed"}' | jq '{id, status}'
```

**Expected response** (`200 OK`):

```json
{"id": "<EDGE_ID>", "status": "confirmed"}
```

**Pass criteria**: HTTP 200, `status == "confirmed"`.

> Valid status values: `discovered`, `confirmed`, `rejected`.

---

## TC-10 — Verify Curation Persists

| | |
|---|---|
| **Endpoint** | `GET /api/v1/edges/{id}` |
| **Auth** | Bearer token required |
| **Purpose** | Confirms the curation change from TC-09 was persisted to the database |

```bash
curl -s "${BASE_URL}/api/v1/edges/${EDGE_ID}" \
  -H "Authorization: Bearer ${TOKEN}" | \
  jq '{id, status, curated_by, curated_at}'
```

**Expected response** (`200 OK`):

```json
{
  "id": "<EDGE_ID>",
  "status": "confirmed",
  "curated_by": "<username-or-null>",
  "curated_at": "<ISO-timestamp>"
}
```

**Pass criteria**: HTTP 200, `status == "confirmed"`, `curated_at` is a valid timestamp.

---

## TC-11 — Export Graph (JSON)

| | |
|---|---|
| **Endpoint** | `GET /api/v1/export/graph?format=json` |
| **Auth** | Bearer token required |
| **Purpose** | Confirms the full graph can be exported in JSON format |

```bash
curl -s "${BASE_URL}/api/v1/export/graph?format=json" \
  -H "Authorization: Bearer ${TOKEN}" \
  -o /tmp/archlens-graph-export.json \
  -w "HTTP %{http_code}, Size: %{size_download} bytes\n"

# Verify it's valid JSON with node/edge content
jq '{nodes: (.nodes | length), edges: (.edges | length)}' /tmp/archlens-graph-export.json
rm -f /tmp/archlens-graph-export.json
```

**Expected**: HTTP 200, valid JSON, `nodes` and `edges` arrays present with counts > 0.

**Pass criteria**: HTTP 200, file is valid JSON, `nodes > 0`.

---

## TC-12 — Export Edges (CSV)

| | |
|---|---|
| **Endpoint** | `GET /api/v1/export/edges?format=csv` |
| **Auth** | Bearer token required |
| **Purpose** | Confirms the edges list can be exported in CSV format |

```bash
curl -s "${BASE_URL}/api/v1/export/edges?format=csv" \
  -H "Authorization: Bearer ${TOKEN}" \
  -o /tmp/archlens-edges-export.csv \
  -w "HTTP %{http_code}, Size: %{size_download} bytes\n"

# Verify CSV has header row and data
head -3 /tmp/archlens-edges-export.csv
wc -l /tmp/archlens-edges-export.csv
rm -f /tmp/archlens-edges-export.csv
```

**Expected**: HTTP 200, CSV content, `Content-Disposition: attachment; filename=...` header,
at least 2 lines (header + data).

**Pass criteria**: HTTP 200, valid CSV with a header row, at least 1 data row.

---

## TC-13 — Scan Retry Workflow

| | |
|---|---|
| **Endpoints** | `GET /api/v1/scans/{id}` → `POST /api/v1/scans/{id}/retry` |
| **Auth** | Bearer token required |
| **Purpose** | Confirms the retry mechanism works for scans with failed repos |

**Prerequisites**: A scan that has at least one `failed` repo (from a previous test run, or
by temporarily revoking Bitbucket access mid-scan).

**Step 1 — Find a scan with failures:**

```bash
# List recent scans, find one with failed > 0
curl -s "${BASE_URL}/api/v1/scans" \
  -H "Authorization: Bearer ${TOKEN}" | \
  jq '.items[] | select(.failed > 0) | {id, status, total_repos, scanned, failed}' | head -1

# OR use the SCAN_ID from TC-07 if it had failures
RETRY_SCAN_ID="<SCAN_ID_WITH_FAILURES>"
```

**Step 2 — Trigger a retry (failed repos only):**

```bash
RETRY_RESP=$(curl -s -X POST "${BASE_URL}/api/v1/scans/${RETRY_SCAN_ID}/retry" \
  -H "Authorization: Bearer ${TOKEN}" \
  -H 'Content-Type: application/json' \
  -d '{"mode": "failed_only"}')

echo "$RETRY_RESP" | jq .
# The retry returns the SAME scan ID (not a new one)
RETRY_ID=$(echo "$RETRY_RESP" | jq -r .id)
echo "RETRY_ID=${RETRY_ID}"
```

**Expected response** (`200 OK`):

```json
{
  "id": "<SAME_SCAN_ID>",
  "status": "queued",
  "trigger_type": "retry",
  "total_repos": <N>,
  "scanned": <unchanged — previously scanned repos stay counted>,
  "failed": <count of repos that have reached the retry limit of 3>
}
```

**Step 3 — Poll for completion using the ID from Step 2:**

```bash
# Use RETRY_ID captured from Step 2 (do NOT call retry again)
while true; do
  STATUS=$(curl -s "${BASE_URL}/api/v1/scans/${RETRY_ID}" \
    -H "Authorization: Bearer ${TOKEN}" | jq -r .status)
  echo "$(date -u +%H:%M:%S) retry status=${STATUS}"
  [[ "$STATUS" == "succeeded" || "$STATUS" == "failed" || "$STATUS" == "partial" ]] && break
  sleep 15
done
```

**Pass criteria**: HTTP 200 on retry POST, `trigger_type == "retry"`, scan reaches a terminal
status (`succeeded`, `partial`, or `failed`).

---

## §14 Success Criteria Assessment

This section records the measured outcomes of the smoke test against the Phase 4 acceptance
criteria. Complete this table after running all test cases.

### Measurement Steps

| Metric | How to Measure |
|--------|---------------|
| **All health checks passing** | TC-01 + TC-02 both return HTTP 200 with healthy status |
| **Scan completes end-to-end** | TC-07 reaches `status == "succeeded"` |
| **Zero false negatives in scan** | TC-07 `failed == 0` |
| **Graph queryable after scan** | TC-08 returns `nodes > 0`, `edges > 0` |
| **Edge curation persists** | TC-10 `status == "confirmed"` after round-trip |
| **Export succeeds (JSON + CSV)** | TC-11 returns valid JSON, TC-12 returns valid CSV |
| **Retry workflow functional** | TC-13 retry POST succeeds, scan re-queues |
| **Web UI accessible** | TC-03 returns HTTP 200, UI renders in browser |
| **Settings encryption active** | TC-05 `pat_masked == "****"` (PAT never in plaintext) |
| **Prod overlay valid** | `docker compose -f docker-compose.yml -f docker-compose.prod.yml config` exits 0 |

### Sign-off Table

| Metric | Target | Measured Value | Pass / Fail | Assessed By | Date |
|--------|--------|---------------|-------------|-------------|------|
| Health live | HTTP 200, `status=ok` | | | | |
| Health ready | HTTP 200, worker alive | | | | |
| Web UI loads | HTTP 200, no blank screen | | | | |
| Settings PUT | HTTP 200, PAT masked | | | | |
| Settings GET | `pat_masked` present, no `pat` | | | | |
| Bitbucket projects | HTTP 200, items > 0 | | | | |
| Scan succeeds | `status=succeeded`, `failed=0` | | | | |
| Graph query | nodes ≥ 1, edges ≥ 0 | | | | |
| Edge curation | `status=confirmed` persists | | | | |
| Export JSON | HTTP 200, valid JSON | | | | |
| Export CSV | HTTP 200, valid CSV | | | | |
| Scan retry | HTTP 200, `trigger_type=retry` | | | | |
| Prod overlay YAML | `docker compose config` exit 0 | | | | |

### Metrics Requiring Pilot Data

The following metrics **cannot be assessed until a pilot deployment is running** with real
Bitbucket repositories:

- Scan throughput (repos/hour)
- Graph size at production scale (node/edge counts)
- Export file sizes for real datasets
- Worker memory usage under load

The following metrics **can be assessed immediately** on a fresh deployment with any
accessible Bitbucket instance:

- All health check TCs (TC-01, TC-02, TC-03)
- Authentication and settings (TC-04, TC-05)
- Scan creation and completion (TC-07, TC-13)
- Graph and edge operations (TC-08, TC-09, TC-10)
- Export functionality (TC-11, TC-12)

### Overall Sign-off

| Role | Name | Signature | Date |
|------|------|-----------|------|
| Deploying Engineer | | | |
| Technical Lead | | | |
