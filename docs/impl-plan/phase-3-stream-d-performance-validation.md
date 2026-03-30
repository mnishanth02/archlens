# Phase 3 Stream D — Performance Tuning + Export Validation

> **Phase**: 3 (Integration and Contracts)
> **Stream**: D — Performance optimization, export validation, rescan semantics verification
> **Model used for planning**: Claude Sonnet 4.6
> **Source of truth**: `docs/development-plan.md` §5 (Phase 3), §13 (Performance), §14 (Success Criteria)

---

## 1. Scope & Goals

This stream addresses three interlocking concerns that must all be resolved before Phase 3 can be declared done:

### 1.1 Performance Tuning

The primary bottleneck is **graph payload size**. For a graph with 200 services and ~600 edges, where each edge carries 5+ `EvidenceItem` objects (each with `file`, `locator`, `detail`, `kind`, `confidence`, `source_scan_id`), the raw `SubgraphResponse` JSON can easily exceed 2–5 MB. Even with fast queries, serializing and transferring that payload from API → browser exceeds the 3-second target.

**Goals:**
- Reduce `SubgraphResponse` wire size by ≥70% for typical 200-node graphs by truncating evidence in list/subgraph views.
- Add `max_nodes` cap (default 250) to subgraph queries so responses are always bounded.
- Verify EXPLAIN plans for the two most expensive queries (subgraph CTE + neighbor expansion).
- Add any missing composite indexes identified during query analysis.
- Achieve the §14 target: **graph load time <3 s** measured from API response received to graph fully rendered in browser.

### 1.2 Export Validation

The streaming export endpoints were built as MVP scaffolding. Before Phase 3 is complete they must be validated for:
- Correct CSV structure (headers, quoting, evidence flattening).
- Valid streamed JSON (array wrapping, proper comma placement, no truncation).
- Filter passthrough parity with the list endpoints.
- Memory-stable behavior under large datasets (1 000+ nodes).

### 1.3 Rescan Semantics Verification

`upsert_edge` and `merge_evidence` implement rules that are critical to correctness but have no dedicated integration test suite:
- Curated edges (`confirmed` / `rejected`) must survive rescans unchanged.
- Evidence arrays must grow (deduplicated) across scans, never reset.
- `first_seen_scan_id` must never be overwritten once set.
- Confidence must be recomputed from the full merged evidence set after each rescan.

**Out of scope for this stream:** Redis caching, CDN, WebSocket push, auth changes, OpenAPI client regeneration (Stream C).

---

## 2. Prerequisites

| Prerequisite | Where to verify |
|---|---|
| Phase 2 graph explorer merged and green | `git log --oneline apps/web/src/features/graph` |
| `POST /api/v1/scans/{scan_id}/trigger` operational | `tests/integration/` passes |
| `upsert_edge` and `merge_evidence` present in `services/graph.py` | grep for function signatures |
| Alembic head applied to local dev DB | `alembic current` shows no pending |
| `pnpm api:test` baseline passing | run before any changes |
| Docker Compose stack healthy (`apps/api`, PostgreSQL 15) | `docker compose ps` |

---

## 3. File Inventory

Files that will be **modified**:

| File | Change |
|---|---|
| `apps/api/src/archlens/schemas/graph.py` | Add `evidence_count` field to `EdgeOut`; add `EdgeOutSummary` with truncated evidence; add `include_evidence` param to `EdgeQueryParams`; add `max_nodes` + `truncated` to `SubgraphResponse` |
| `apps/api/src/archlens/services/graph.py` | Apply evidence truncation in `query_subgraph`, `list_edges`; add `max_nodes` guard; add `include_evidence` flag; fix mid-stream export error handling |
| `apps/api/src/archlens/routes/graph.py` | Wire `include_evidence`, `max_nodes` query params; propagate filter params to export endpoints |
| `apps/api/src/archlens/db/models.py` | Add any missing composite indexes identified in §4.5 (via new Alembic migration) |

Files that will be **created**:

| File | Purpose |
|---|---|
| `apps/api/tests/integration/test_rescan_semantics.py` | §8 rescan verification tests |
| `apps/api/tests/integration/test_export_validation.py` | §7 export correctness tests |
| `apps/api/tests/integration/test_graph_performance.py` | §9 timing benchmark tests |
| `alembic/versions/<hash>_add_composite_indexes.py` | Migration for composite indexes (if needed) |

Files that will be **read / referenced** but not changed:

- `apps/api/src/archlens/db/models.py` — current indexes
- `apps/api/tests/conftest.py` — shared fixtures
- `docs/development-plan.md` §8 (error codes), §14 (success criteria)

---

## 4. Graph Payload Optimization

### 4.1 Evidence Truncation for List/Subgraph Responses

**Problem:** `EdgeOut` always includes the full `evidence: list[EvidenceItem]`. For a 200-service graph with 600 edges × 5 evidence items × ~200 bytes/item = **~600 KB of evidence JSON** in every subgraph response. The frontend only renders a summary badge (`N evidence items`) until the user opens the detail panel.

**Solution:** Add an `evidence_count` field and a query parameter `include_evidence` (default `false` for list/subgraph, `true` for single-edge detail). In list and subgraph views, return at most `evidence_preview_limit` (default 2) items so the UI can show kind/source badges.

**Schema changes** (`schemas/graph.py`):

```python
class EdgeOut(BaseModel):
    id: str
    source_id: str
    target_id: str
    type: EdgeType
    confidence: Confidence
    # evidence is now Optional — absent when include_evidence=False
    evidence: list[EvidenceItem] | None = None
    # Always present so the UI can render "N items" without evidence payload
    evidence_count: int = 0
    # Preview: first 2 items regardless of include_evidence flag
    evidence_preview: list[EvidenceItem] = Field(default_factory=list)
    status: EdgeStatus
    first_seen_scan_id: str | None = None
    last_seen_scan_id: str | None = None
    curation_note: str | None = None
    curated_by: str | None = None
    curated_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_orm_truncated(
        cls,
        edge: Edge,
        include_evidence: bool = False,
        preview_limit: int = 2,
    ) -> "EdgeOut":
        evidence_list: list[dict[str, Any]] = edge.evidence or []
        return cls(
            id=edge.id,
            source_id=edge.source_id,
            target_id=edge.target_id,
            type=edge.type,
            confidence=edge.confidence,
            evidence=evidence_list if include_evidence else None,
            evidence_count=len(evidence_list),
            evidence_preview=[
                EvidenceItem(**e) for e in evidence_list[:preview_limit]
            ],
            status=edge.status,
            first_seen_scan_id=edge.first_seen_scan_id,
            last_seen_scan_id=edge.last_seen_scan_id,
            curation_note=edge.curation_note,
            curated_by=edge.curated_by,
            curated_at=edge.curated_at,
            metadata=edge.metadata_json or {},
            created_at=edge.created_at,
            updated_at=edge.updated_at,
        )
```

**Add `include_evidence` to query params** (`schemas/graph.py`):

```python
class EdgeQueryParams(BaseModel):
    page: int = Field(1, ge=1)
    page_size: int = Field(25, ge=1, le=100)
    type: EdgeType | None = None
    status: EdgeStatus | None = None
    confidence: Confidence | None = None
    source_id: str | None = None
    target_id: str | None = None
    scan_id: str | None = None
    include_evidence: bool = False          # NEW — default off for list views

class GraphQueryParams(BaseModel):
    # ... existing fields ...
    include_evidence: bool = False          # NEW — default off for subgraph
    max_nodes: int = Field(250, ge=1, le=500)   # NEW — hard cap
```

**Service change** — apply truncation in `list_edges` and `query_subgraph`:

```python
# services/graph.py

async def list_edges(
    session: AsyncSession,
    params: EdgeQueryParams,
) -> EdgeListResponse:
    # ... existing query building ...
    rows = (await session.execute(stmt)).scalars().all()
    return EdgeListResponse(
        items=[
            EdgeOut.from_orm_truncated(e, include_evidence=params.include_evidence)
            for e in rows
        ],
        page=params.page,
        page_size=params.page_size,
        total=total,
    )
```

**Expected payload reduction:** 600 edges × (200 bytes evidence_preview[2] vs 1 000 bytes full evidence) = ~480 KB saved → response drops from ~600 KB to ~120 KB for a 200-service graph. Combined with gzip (§4.4), wire size reaches ~15–30 KB.

**Single-edge detail endpoint** — always returns full evidence (no parameter needed):

```python
@router.get("/edges/{edge_id}", response_model=EdgeDetail)
async def get_edge(edge_id: str, ...) -> EdgeDetail:
    edge = await graph_service.get_edge(session, edge_id)
    return EdgeDetail.from_orm_truncated(edge, include_evidence=True)
```

### 4.2 Subgraph Response Pagination / Size Cap

**Problem:** The subgraph endpoint returns all matching nodes and edges. For large graphs or shallow depth on a highly-connected root node, this can be unbounded.

**Solution:** Add `max_nodes: int = 250` to `GraphQueryParams`. When the raw query would return more nodes, truncate to the first `max_nodes` (ordered by `node.created_at ASC` for determinism), include only edges where both endpoints are in the truncated set, and set `truncated: bool = True` in the response.

**Schema change** (`schemas/graph.py`):

```python
class SubgraphResponse(BaseModel):
    nodes: list[NodeOut]
    edges: list[EdgeOut]
    truncated: bool = False         # NEW
    total_nodes_matched: int = 0    # NEW — before truncation
```

**Service change** (`services/graph.py`):

```python
async def query_subgraph(
    session: AsyncSession,
    params: GraphQueryParams,
) -> SubgraphResponse:
    # ... existing CTE construction ...

    # Apply max_nodes cap BEFORE fetching edges
    all_node_ids: list[str] = (
        await session.execute(select(Node.id).where(...).order_by(Node.created_at))
    ).scalars().all()

    total_matched = len(all_node_ids)
    truncated = total_matched > params.max_nodes
    node_ids = all_node_ids[: params.max_nodes]

    # Fetch node objects
    nodes = (
        await session.execute(select(Node).where(Node.id.in_(node_ids)))
    ).scalars().all()

    # Only edges where BOTH endpoints are in the surviving set
    node_id_set = set(node_ids)
    edges_stmt = (
        select(Edge)
        .where(Edge.source_id.in_(node_id_set))
        .where(Edge.target_id.in_(node_id_set))
        .where(...)  # existing edge filters
    )
    edges = (await session.execute(edges_stmt)).scalars().all()

    return SubgraphResponse(
        nodes=[NodeOut.model_validate(n) for n in nodes],
        edges=[
            EdgeOut.from_orm_truncated(e, include_evidence=params.include_evidence)
            for e in edges
        ],
        truncated=truncated,
        total_nodes_matched=total_matched,
    )
```

**Frontend contract:** The React graph explorer already shows a warning at 200 nodes. Update the threshold check to use `response.truncated` + `response.total_nodes_matched` instead of `response.nodes.length > 200` so the message is accurate.

### 4.3 Lazy Evidence Loading Strategy

**Pattern:** Frontend requests full evidence only when the user opens an edge's detail side-panel.

**Current flow:**
1. `GET /api/v1/graph?root_node_id=X` → `SubgraphResponse` with truncated evidence
2. User clicks edge → frontend calls `GET /api/v1/edges/{edge_id}` (already exists)
3. Edge detail endpoint returns `EdgeDetail` with `include_evidence=True` (full evidence)

**No new endpoint needed.** The existing `GET /api/v1/edges/{edge_id}` always returns full evidence. The change is purely in the subgraph/list endpoints (§4.1).

**Frontend update required** (`apps/web/src/features/graph`): When the edge detail panel mounts, if `evidence` is `null` on the cached edge, fire `GET /edges/{edge_id}` via TanStack Query and render a loading skeleton. Use `evidence_count` for the badge count before the detail is fetched.

```typescript
// In EdgeDetailPanel.tsx
const { data: edgeDetail, isLoading } = useQuery({
  queryKey: ['edge', edgeId],
  queryFn: () => apiClient.getEdge(edgeId),
  // Only fetch when panel is open and evidence is not yet loaded
  enabled: panelOpen && cachedEdge?.evidence === null,
  staleTime: 30_000,
});
```

### 4.4 Response Compression

**Ensure gzip is active for API responses.** FastAPI + uvicorn do not enable gzip by default; add `GZipMiddleware` to `apps/api/src/archlens/main.py`:

```python
from starlette.middleware.gzip import GZipMiddleware

# In create_app() / app factory, after CORS middleware:
app.add_middleware(GZipMiddleware, minimum_size=1024)
```

The `minimum_size=1024` ensures compression only activates for responses ≥1 KB (avoids overhead on small JSON responses). For a 120 KB truncated subgraph payload, gzip typically achieves 5–8× compression → ~15–25 KB on the wire.

**Verify the Docker Compose Nginx/proxy config** (if any) also passes `Accept-Encoding: gzip` from the browser through to the API. If Nginx terminates the connection and re-proxies without compression, add:

```nginx
gzip on;
gzip_types application/json text/plain;
gzip_min_length 1024;
```

### 4.5 Database Query Optimization

**Step 1 — Capture EXPLAIN ANALYZE for the two hot queries.**

Run these in psql (or via `asyncpg` in a test) against a seeded 200-node dataset:

```sql
-- Query 1: Subgraph CTE for root_node_id expansion at depth=2
EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
WITH RECURSIVE subgraph(node_id, depth) AS (
    SELECT $1::text, 0
    UNION ALL
    SELECT
        CASE WHEN e.source_id = sg.node_id THEN e.target_id ELSE e.source_id END,
        sg.depth + 1
    FROM subgraph sg
    JOIN edges e
      ON (e.source_id = sg.node_id OR e.target_id = sg.node_id)
     AND sg.depth < $2
)
SELECT DISTINCT node_id FROM subgraph;

-- Query 2: Neighbor expansion (outbound, depth=3)
EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
WITH RECURSIVE neighbors(node_id, depth) AS (
    SELECT $1::text, 0
    UNION ALL
    SELECT e.target_id, n.depth + 1
    FROM neighbors n
    JOIN edges e ON e.source_id = n.node_id
    WHERE n.depth < 3
)
SELECT DISTINCT node_id, depth FROM neighbors;

-- Query 3: Full-text node search with ILIKE
EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
SELECT id, type, name FROM nodes
WHERE LOWER(name) LIKE LOWER('%payment%')
   OR EXISTS (
       SELECT 1 FROM node_aliases na
       WHERE na.node_id = nodes.id
         AND na.normalized_alias LIKE '%payment%'
   )
LIMIT 100;
```

**Step 2 — Identify missing indexes.**

From the EXPLAIN output, look for `Seq Scan` on `edges` when filtering by `(source_id OR target_id)`. The current separate indexes on `source_id` and `target_id` may not be used efficiently for `OR` conditions; PostgreSQL may prefer a bitmap OR. If the plan shows sequential scans:

**Add a composite index on `(source_id, target_id)` and consider a GIN index on `evidence` if evidence-content filtering is ever added.** The migration (only if EXPLAIN confirms it is needed):

```python
# alembic/versions/<hash>_add_composite_indexes.py

def upgrade() -> None:
    op.create_index(
        "idx_edges_source_target",
        "edges",
        ["source_id", "target_id"],
        unique=False,
    )
    # Composite for common list_edges filter: (type, status)
    op.create_index(
        "idx_edges_type_status",
        "edges",
        ["type", "status"],
        unique=False,
    )
    # Composite for confidence + status filtering
    op.create_index(
        "idx_edges_status_confidence",
        "edges",
        ["status", "confidence"],
        unique=False,
    )

def downgrade() -> None:
    op.drop_index("idx_edges_status_confidence", table_name="edges")
    op.drop_index("idx_edges_type_status", table_name="edges")
    op.drop_index("idx_edges_source_target", table_name="edges")
```

**Step 3 — `ANALYZE` the tables after seeding test data** (ensures query planner statistics are current):

```sql
ANALYZE nodes;
ANALYZE edges;
ANALYZE node_aliases;
```

**Step 4 — Verify `lower(name)` index usage.** The existing `idx_nodes_name_lower` functional index is defined on `lower(name)`. The ILIKE query must be written as `lower(name) LIKE lower($1)` (not `name ILIKE $1`) to use the index. Confirm `search_nodes` in the service layer uses this form.

---

## 5. Pagination and Filtering Tightening

### 5.1 Consistent `max page_size` Enforcement

Audit all list endpoints. All must reject `page_size > 100` with a 422 Validation Error (FastAPI does this automatically when `le=100` is set in the Pydantic field). Verify:

| Endpoint | Current `page_size` limit | Action |
|---|---|---|
| `GET /nodes` | max 100 via `NodeQueryParams` | ✅ Already correct |
| `GET /edges` | max 100 via `EdgeQueryParams` | ✅ Already correct |
| Subgraph | N/A (no pagination) | N/A — capped via `max_nodes` |
| Exports | N/A (streaming) | N/A |

### 5.2 Missing Filter Parameters

Cross-reference §8 of `development-plan.md` against current route parameters:

| Endpoint | Missing Filters | Resolution |
|---|---|---|
| `GET /nodes` | No `scan_id` filter | Add `scan_id: str | None = None` to `NodeQueryParams`; filter on `nodes.id IN (SELECT node_id FROM scan_node_membership WHERE scan_id = $1)` if that table exists, otherwise document as deferred |
| `GET /edges` | All listed filters present | ✅ |
| `GET /graph` | `q` (text search) propagates correctly | ✅ Verify in service |
| `GET /export/nodes` | No `q` text filter | Add `q` to export_nodes route param |
| `GET /export/edges` | No `scan_id` filter | Add `scan_id` to export_edges route param |

### 5.3 Sort Parameter Support

Add `sort_by` and `sort_dir` to `NodeQueryParams` and `EdgeQueryParams` for deterministic ordering in tests and UI:

```python
class EdgeQueryParams(BaseModel):
    # ... existing fields ...
    sort_by: Literal["created_at", "updated_at", "confidence"] = "created_at"
    sort_dir: Literal["asc", "desc"] = "desc"
```

Service usage:

```python
sort_col = {
    "created_at": Edge.created_at,
    "updated_at": Edge.updated_at,
    "confidence": Edge.confidence,
}[params.sort_by]
order_fn = asc if params.sort_dir == "asc" else desc
stmt = stmt.order_by(order_fn(sort_col))
```

### 5.4 Filter Validation

When an `INVALID_FILTER` is raised, ensure the error envelope matches the §8 contract:

```json
{
  "error": {
    "code": "INVALID_FILTER",
    "message": "Invalid value for filter 'confidence': 'extreme'. Allowed: high, medium, low.",
    "details": { "field": "confidence", "value": "extreme" },
    "request_id": "req_abc123"
  }
}
```

Verify `InvalidFilterError` in `services/graph.py` propagates `field` and `value` in `details`, and that the route handler passes these through to `JSONResponse`.

---

## 6. Error Handling Tightening

### 6.1 Error Response Format Audit

Every error response must match the envelope from §8:

```json
{
  "error": {
    "code": "NODE_NOT_FOUND",
    "message": "Node 'svc:payment-service' not found.",
    "details": {},
    "request_id": "req_abc123"
  }
}
```

Audit checklist:
- [ ] `NODE_NOT_FOUND` (404)
- [ ] `EDGE_NOT_FOUND` (404)
- [ ] `INVALID_FILTER` (400)
- [ ] `EXPORT_FAILED` (500)
- [ ] `VALIDATION_ERROR` (422 — FastAPI default, verify it wraps in our envelope)
- [ ] `UNAUTHORIZED` (401)
- [ ] Unhandled exceptions (500 — verify they don't leak stack traces)

The `request_id` must be injected from the request context. Verify `X-Request-ID` middleware is present in `main.py` and that error handlers read from `request.state.request_id`.

### 6.2 Missing Error Codes

Verify the following error codes from §8 are all reachable and tested:

```python
class ErrorCode(str, Enum):
    SCAN_NOT_FOUND = "SCAN_NOT_FOUND"
    NODE_NOT_FOUND = "NODE_NOT_FOUND"
    EDGE_NOT_FOUND = "EDGE_NOT_FOUND"
    BITBUCKET_CONNECTION_FAILED = "BITBUCKET_CONNECTION_FAILED"
    BITBUCKET_AUTH_FAILED = "BITBUCKET_AUTH_FAILED"
    SCAN_ALREADY_RUNNING = "SCAN_ALREADY_RUNNING"
    INVALID_FILTER = "INVALID_FILTER"
    EXPORT_FAILED = "EXPORT_FAILED"
    UNAUTHORIZED = "UNAUTHORIZED"
    VALIDATION_ERROR = "VALIDATION_ERROR"
```

`EXPORT_FAILED` is the one most likely to be missing proper propagation — see §6.3.

### 6.3 Error Handling in Export Endpoints

**Problem:** Export endpoints use `StreamingResponse` with an `AsyncIterator[str]` generator. If the generator raises an exception after the HTTP 200 header has been sent, the client receives a truncated response with no error indicator (the HTTP status is already committed).

**Mitigation strategy:**

```python
# services/graph.py

async def export_edges_csv(
    session: AsyncSession,
    params: EdgeQueryParams,
) -> AsyncIterator[str]:
    try:
        yield "id,source_id,target_id,type,confidence,status,...\n"
        async for edge in _stream_edges(session, params):
            try:
                yield _edge_to_csv_row(edge)
            except Exception as row_err:
                # Log but skip malformed rows rather than truncating
                logger.error(
                    "export_edges_csv: row serialization failed",
                    edge_id=edge.id,
                    error=str(row_err),
                )
    except Exception as stream_err:
        # At this point the HTTP 200 is committed; we cannot change the status.
        # Log with full context so ops can correlate with the truncated download.
        logger.error(
            "export_edges_csv: stream failed",
            error=str(stream_err),
            exc_info=True,
        )
        raise ExportFailedError(f"Export stream failed: {stream_err}") from stream_err
```

For **JSON exports**, append a sentinel object at the end of the array to allow clients to detect truncation:

```python
async def export_edges_json(session, params) -> AsyncIterator[str]:
    yield '{"edges":['
    first = True
    try:
        async for edge in _stream_edges(session, params):
            prefix = "" if first else ","
            first = False
            yield prefix + edge.model_dump_json()
        yield '],"truncated":false}\n'
    except Exception:
        logger.error("export_edges_json: stream failed", exc_info=True)
        yield '],"truncated":true,"error":"stream_interrupted"}\n'
```

---

## 7. Export Validation

### 7.1 CSV Format Correctness

**Validation checklist:**
- Header row present as first line.
- All 13+ expected columns present (`id`, `source_id`, `target_id`, `type`, `confidence`, `status`, `evidence_count`, `evidence_sources`, `evidence_summary`, `first_seen_scan_id`, `last_seen_scan_id`, `created_at`, `updated_at`).
- Values with commas, newlines, or quotes are properly RFC 4180-quoted.
- `evidence_summary` column flattens to `kind:file:locator | kind:file:locator` format.
- `evidence_sources` column contains distinct `source_scan_id` values joined by `|`.
- `None` / `null` fields render as empty string, not the string `"None"`.

**Test approach** (see §10.2 for full test code):

```python
import csv, io

rows = list(csv.DictReader(io.StringIO(csv_text)))
assert rows[0]["type"] == "CALLS"
assert "," not in rows[0]["id"] or rows[0]["id"].startswith('"')
assert rows[0]["evidence_count"] == str(expected_count)
```

### 7.2 JSON Format Correctness

**Validation checklist for the new envelope format:**
- Top-level object has `edges` (or `nodes`) key containing a JSON array.
- `truncated` boolean key always present.
- Each array element is a complete, valid JSON object (no split objects across chunks).
- Array is properly comma-separated (no trailing comma after last element, no missing comma between elements).
- `evidence` array within each edge is valid JSON.
- `created_at` / `updated_at` serialized as ISO 8601 strings.

**Test approach:**

```python
import json

payload = json.loads("".join(chunks))   # join all StreamingResponse chunks
assert "edges" in payload
assert isinstance(payload["edges"], list)
assert payload["truncated"] is False
for edge in payload["edges"]:
    assert "id" in edge
    assert "evidence_count" in edge
```

### 7.3 Filter Passthrough to Exports

The export endpoints must honour the same filter params as the list endpoints. Specifically:

| Export Endpoint | Filters that MUST pass through |
|---|---|
| `GET /export/nodes` | `type`, `repo_id`, `q` (text search) |
| `GET /export/edges` | `type`, `status`, `confidence`, `scan_id`, `source_id`, `target_id` |
| `GET /export/graph` | `root_node_id`, `depth`, `node_types`, `edge_types`, `status`, `confidence` |

**Test:** Seed 10 edges with `status=confirmed` and 10 with `status=discovered`. Export with `?status=confirmed`. Assert exactly 10 rows in CSV and exactly 10 objects in JSON.

### 7.4 Large Dataset Export Testing

**Goal:** Verify that exporting 1 000 nodes and 3 000 edges does not exhaust memory (the async streaming generator must not accumulate results in a list).

**Test approach:** Use `tracemalloc` to measure peak memory during export:

```python
import tracemalloc, asyncio

async def test_large_export_memory(session_with_large_dataset):
    tracemalloc.start()
    chunks = []
    async for chunk in export_edges_csv(session, params):
        chunks.append(chunk)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    # Peak memory should be proportional to batch size, not total dataset
    assert peak < 50 * 1024 * 1024, f"Export used {peak / 1024 / 1024:.1f} MB peak"
```

**Implementation check:** Confirm the service uses `yield` inside a loop that calls `session.execute()` with a server-side cursor / `scalars().partitions(batch_size)` rather than loading all rows into memory first.

If `export_edges_csv` currently does `rows = (await session.execute(stmt)).scalars().all()` before streaming, refactor to use `stream_scalars`:

```python
# Streaming from DB with asyncpg server-side cursor
result = await session.stream_scalars(stmt)
async for edge in result:
    yield _edge_to_csv_row(edge)
```

### 7.5 Export Filename Conventions

Verify filenames match the pattern: `archlens_<resource>_<YYYYMMDD_HHMMSS>.<ext>`:

```python
# Expected examples:
# archlens_edges_20240115_143022.csv
# archlens_nodes_20240115_143022.json
# archlens_graph_20240115_143022.csv

import re

FILENAME_PATTERN = re.compile(
    r"archlens_(edges|nodes|graph)_\d{8}_\d{6}\.(csv|json)"
)

def test_export_filename_header(response):
    disposition = response.headers["content-disposition"]
    assert "attachment" in disposition
    match = FILENAME_PATTERN.search(disposition)
    assert match, f"Unexpected filename format in: {disposition}"
```

---

## 8. Rescan Semantics Verification

The rescan contract is: **a rescan that re-discovers an edge updates evidence and `last_seen_scan_id` but never destroys curation state, never resets `first_seen_scan_id`, and always recomputes confidence from the full merged evidence set.**

### 8.1 Edge Preservation Rules

**Rule:** An edge with `status=confirmed` or `status=rejected` that is re-discovered in a new scan must remain in its curated status. The rescan must NOT reset status to `discovered`.

**Verification scenario:**

| State | Before rescan | After rescan |
|---|---|---|
| `status` | `confirmed` | `confirmed` ✅ |
| `curated_by` | `"alice"` | `"alice"` ✅ |
| `curation_note` | `"Verified"` | `"Verified"` ✅ |
| `curated_at` | `2024-01-10T10:00Z` | `2024-01-10T10:00Z` ✅ |
| `last_seen_scan_id` | `"scan1"` | `"scan2"` ✅ (updated) |

**Code path to verify** (`services/graph.py` → `upsert_edge`):

```python
# The upsert must NOT include status/curated_by/curated_at in the ON CONFLICT DO UPDATE
# when the existing status is confirmed or rejected.
# Confirm the SQL upsert uses:
#   status = CASE WHEN excluded.status = 'discovered' THEN nodes.status ELSE excluded.status END
# OR that the service reads existing status first and only passes through curation fields
# if they are None in the new input.
```

### 8.2 Rejected Edge Persistence

**Rule:** `status=rejected` edges must remain in the database across rescans and must be included in exports (filtered by `status=rejected`).

**Scenario:** Edge A→B is rejected by a curator. A rescan re-discovers A→B. The edge must still be `rejected` after the rescan, still appear in `GET /edges?status=rejected`, and still appear in a CSV export with `status=rejected`.

### 8.3 Evidence Appending

**Rule:** `merge_evidence` deduplicates by `(kind, file, locator)` tuple. New evidence with a matching key replaces the old item; items in the existing set with no match in the new set are preserved.

**Verification scenarios for `merge_evidence`:**

```
Scenario A — Pure append (no overlapping keys):
  existing = [{"kind": "config", "file": "pom.xml", "locator": "dependency[0]", ...}]
  new      = [{"kind": "code",   "file": "App.java", "locator": "line:42",       ...}]
  expected = [existing[0], new[0]]  # both preserved

Scenario B — Key collision (new replaces old):
  existing = [{"kind": "config", "file": "pom.xml", "locator": "dependency[0]", "detail": "v1"}]
  new      = [{"kind": "config", "file": "pom.xml", "locator": "dependency[0]", "detail": "v2"}]
  expected = [{"kind": "config", "file": "pom.xml", "locator": "dependency[0]", "detail": "v2"}]

Scenario C — Mix of colliding and new:
  existing = [ev_a, ev_b]   # keys: (config, pom.xml, dep[0]), (code, App.java, line:42)
  new      = [ev_a_updated, ev_c]   # keys: (config, pom.xml, dep[0]), (filename, Dockerfile, line:1)
  expected = [ev_a_updated, ev_b, ev_c]   # ev_a updated, ev_b preserved, ev_c added

Scenario D — Empty new evidence (e.g., file was deleted):
  existing = [ev_a, ev_b]
  new      = []
  expected = [ev_a, ev_b]   # no evidence is lost; only new evidence triggers merge
```

### 8.4 `first_seen_scan_id` Preservation

**Rule:** The `first_seen_scan_id` field is set on the first scan that creates the edge and must never be overwritten by subsequent scans.

**SQL verification in `upsert_edge`:**

```sql
-- The ON CONFLICT clause must use:
first_seen_scan_id = COALESCE(edges.first_seen_scan_id, EXCLUDED.first_seen_scan_id)
-- NOT:
first_seen_scan_id = EXCLUDED.first_seen_scan_id
```

**Test scenario:**

```
Scan 1: creates edge A→B with first_seen_scan_id="scan1"
Scan 2: re-discovers edge A→B
After scan 2: first_seen_scan_id must still be "scan1"
```

### 8.5 `last_seen_scan_id` Update

**Rule:** Every rescan that re-discovers an edge must update `last_seen_scan_id` to the current scan's ID.

**Test scenario:**

```
Before rescan: last_seen_scan_id = "scan1"
Rescan with scan_id = "scan2" re-discovers the edge
After rescan:  last_seen_scan_id = "scan2"
```

**SQL verification:** `last_seen_scan_id = EXCLUDED.last_seen_scan_id` in the ON CONFLICT clause.

### 8.6 Confidence Recalculation on Rescan

**Rule:** After evidence is merged, `compute_confidence` is called on the full merged evidence list and the result is stored as the new `confidence`.

**Confidence rules (from §3 exploration):**
- Any `high` evidence → `high`
- 2+ `medium` evidence → `high`
- 1 `medium` evidence → `medium`
- Only `low` evidence → `low`

**Rescan promotion scenario:**

```
Before rescan:
  evidence = [{"kind": "config", "confidence": "low"}]
  confidence = "low"

Rescan adds:
  new_evidence = [{"kind": "code", "confidence": "medium"}]

After merge:
  evidence = [low_item, medium_item]
  confidence = "medium"   ← promoted by merge_evidence + compute_confidence

Second rescan adds:
  new_evidence = [{"kind": "config", "confidence": "medium"}]

After second merge:
  evidence = [low_item, medium_item_1, medium_item_2]
  confidence = "high"   ← 2x medium promotes to high
```

**Demotion scenario** (if high-confidence evidence file is removed):

```
Before:
  evidence = [{"confidence": "high", ...}, {"confidence": "low", ...}]
  confidence = "high"

Rescan replaces the high-confidence item with a low-confidence version:
  new_evidence = [{"kind": "code", "confidence": "low", "file": "same-file", "locator": "same"}]
  (same key → replaces the high item)

After merge:
  evidence = [{"confidence": "low"}, {"confidence": "low"}]
  confidence = "low"   ← demoted
```

Note: Demotion only applies to `discovered` edges. `confirmed` edges should be investigated — plan decision: **confidence is always recomputed regardless of curation status**, because confidence reflects evidence quality. Curation status and confidence are independent.

### 8.7 Node Metadata Merge on Rescan

**Rule:** `upsert_node` merges `metadata_json` dictionaries. New keys from the rescan are added. Existing keys are updated if the new scan provides them. Keys present only in the old metadata are preserved (not deleted).

**Verification scenario:**

```
Before rescan:
  metadata = {"language": "Java", "framework": "Spring Boot", "port": 8080}

Rescan provides:
  new_metadata = {"language": "Java", "version": "17", "port": 8081}

After merge:
  metadata = {
    "language": "Java",           # unchanged (same value)
    "framework": "Spring Boot",   # preserved (not in new metadata)
    "port": 8081,                 # updated (new scan wins)
    "version": "17",              # added (new key)
  }
```

**Code verification** — the merge must be `existing | new` (new wins on collision) in Python dict merge semantics:

```python
merged = {**existing_metadata, **new_metadata}  # new_metadata wins
```

---

## 9. Performance Benchmarks

All benchmark tests use `pytest-benchmark` or plain `time.monotonic()` with assertions. No external timing framework is needed — the tests use `asyncio` and direct DB seeding.

### 9.1 Graph Load Time Test

**Goal:** Seed 200 Service nodes + ~600 CALLS edges (3 edges per service average). Measure the time from the start of `query_subgraph()` to the last byte serialized. Target: <500 ms for the service layer (leaving budget for network + frontend rendering to reach the 3 s wall-clock target).

```python
# apps/api/tests/integration/test_graph_performance.py

import asyncio
import time
import pytest
from archlens.services.graph import query_subgraph
from archlens.schemas.graph import GraphQueryParams

pytestmark = pytest.mark.integration


@pytest.fixture
async def large_graph(session_factory):
    """Seed 200 Service nodes and ~600 CALLS edges."""
    async with session_factory() as session:
        node_ids = []
        for i in range(200):
            node = await upsert_node(
                session,
                NodeUpsertInput(
                    id=f"svc:service-{i:03d}",
                    type="Service",
                    name=f"service-{i:03d}",
                    repo_id=None,
                    metadata={},
                    aliases=[],
                ),
            )
            node_ids.append(node.id)
        await session.commit()

        # Create ~600 edges: each node calls 3 others (random, no self-loops)
        import random
        random.seed(42)
        for src_id in node_ids:
            targets = random.sample([n for n in node_ids if n != src_id], 3)
            for tgt_id in targets:
                await upsert_edge(
                    session,
                    EdgeUpsertInput(
                        source_id=src_id,
                        target_id=tgt_id,
                        type="CALLS",
                        evidence=[
                            {
                                "kind": "code",
                                "file": f"src/main/java/Client{random.randint(0, 99)}.java",
                                "locator": f"line:{random.randint(1, 500)}",
                                "detail": "RestTemplate.getForEntity",
                                "confidence": "medium",
                                "source_scan_id": "perf-scan-1",
                            }
                            for _ in range(5)  # 5 evidence items per edge
                        ],
                        scan_id="perf-scan-1",
                    ),
                )
        await session.commit()
        yield node_ids[0]  # root node ID for subgraph queries


async def test_subgraph_query_time(session, large_graph):
    """Subgraph query for 200 nodes must complete in <500 ms."""
    root_id = large_graph
    params = GraphQueryParams(
        root_node_id=root_id,
        depth=2,
        max_nodes=250,
        include_evidence=False,
    )

    start = time.monotonic()
    result = await query_subgraph(session, params)
    elapsed_ms = (time.monotonic() - start) * 1000

    assert elapsed_ms < 500, (
        f"query_subgraph took {elapsed_ms:.0f} ms (target <500 ms). "
        f"Returned {len(result.nodes)} nodes, {len(result.edges)} edges."
    )
    assert len(result.nodes) > 0
    # Verify evidence truncation is working
    for edge in result.edges:
        assert edge.evidence is None, "Evidence should be None when include_evidence=False"
        assert edge.evidence_count >= 0
        assert len(edge.evidence_preview) <= 2


async def test_subgraph_serialization_time(session, large_graph):
    """Full JSON serialization of subgraph must be <200 ms."""
    import json

    root_id = large_graph
    params = GraphQueryParams(root_node_id=root_id, depth=2, max_nodes=250)

    result = await query_subgraph(session, params)

    start = time.monotonic()
    payload = result.model_dump_json()
    elapsed_ms = (time.monotonic() - start) * 1000

    payload_kb = len(payload) / 1024
    assert elapsed_ms < 200, f"Serialization took {elapsed_ms:.0f} ms"
    assert payload_kb < 300, (
        f"Payload is {payload_kb:.1f} KB (target <300 KB before compression). "
        "Check evidence truncation is applied."
    )
```

### 9.2 Export Performance Test

**Goal:** Export 1 000 nodes and 3 000 edges. Measure time-to-first-byte and total stream time. Verify memory stays below 50 MB peak.

```python
async def test_export_edges_csv_performance(session_with_large_dataset):
    """Streaming CSV export of 3000 edges must complete in <5 s with <50 MB peak memory."""
    import tracemalloc

    params = EdgeQueryParams()  # no filters — all edges
    tracemalloc.start()
    start = time.monotonic()

    chunks = []
    row_count = 0
    first_chunk_time = None
    async for chunk in export_edges_csv(session, params):
        if first_chunk_time is None:
            first_chunk_time = time.monotonic() - start
        chunks.append(chunk)
        row_count += chunk.count("\n")

    total_time = time.monotonic() - start
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    assert first_chunk_time < 1.0, (
        f"Time-to-first-byte was {first_chunk_time:.2f} s (target <1 s)"
    )
    assert total_time < 5.0, f"Total export time {total_time:.2f} s (target <5 s)"
    assert peak_bytes < 50 * 1024 * 1024, (
        f"Peak memory {peak_bytes / 1024 / 1024:.1f} MB (target <50 MB)"
    )
    # -1 for header row
    assert row_count - 1 == 3000, f"Expected 3000 data rows, got {row_count - 1}"
```

### 9.3 Neighbor Expansion Test

**Goal:** Depth-3 expansion from a hub node with 50+ direct neighbors must complete in <300 ms.

```python
async def test_neighbor_expansion_depth3(session, hub_node_fixture):
    """Depth-3 neighbor expansion from a 50-connection hub must complete in <300 ms."""
    hub_id = hub_node_fixture  # node with 50 outbound CALLS edges

    params = NeighborParams(direction="out", depth=3, edge_types=None)

    start = time.monotonic()
    result = await get_neighbors(session, hub_id, params)
    elapsed_ms = (time.monotonic() - start) * 1000

    assert elapsed_ms < 300, (
        f"Neighbor expansion took {elapsed_ms:.0f} ms (target <300 ms). "
        f"Found {len(result.nodes)} nodes."
    )
    assert len(result.nodes) > 50, "Hub should expand to >50 neighbors at depth 3"
```

### 9.4 Search Performance Test

**Goal:** ILIKE text search across 200+ nodes must return results in <100 ms.

```python
async def test_node_search_performance(session, large_graph):
    """ILIKE search across 200 nodes must complete in <100 ms."""
    params = NodeQueryParams(q="service", page=1, page_size=25)

    start = time.monotonic()
    result = await search_nodes(session, params)
    elapsed_ms = (time.monotonic() - start) * 1000

    assert elapsed_ms < 100, (
        f"search_nodes took {elapsed_ms:.0f} ms (target <100 ms). "
        "Check idx_nodes_name_lower functional index is used."
    )
    assert result.total > 0
```

---

## 10. Test Plan

### 10.1 Rescan Semantics Integration Tests

**File:** `apps/api/tests/integration/test_rescan_semantics.py`

```python
"""
Integration tests for rescan semantics.

These tests verify the core invariants of upsert_edge + merge_evidence:
- Curation state is preserved across rescans
- Evidence grows monotonically (deduplicated)
- first_seen_scan_id is immutable once set
- last_seen_scan_id is updated on every rescan that re-discovers the edge
- Confidence is recomputed from full merged evidence
- Node metadata is merged (new wins, old preserved)
"""
import pytest
from datetime import datetime, UTC
from archlens.services.graph import upsert_edge, upsert_node, merge_evidence, compute_confidence
from archlens.schemas.graph import EdgeUpsertInput, NodeUpsertInput
from archlens.db.models import Edge

pytestmark = pytest.mark.integration


# ---------------------------------------------------------------------------
# merge_evidence unit-level tests (pure function, no DB needed)
# ---------------------------------------------------------------------------

def _ev(kind: str, file: str, locator: str, confidence: str = "medium", detail: str = "") -> dict:
    return {
        "kind": kind,
        "file": file,
        "locator": locator,
        "confidence": confidence,
        "detail": detail,
        "source_scan_id": "scan-x",
    }


def test_merge_evidence_pure_append():
    existing = [_ev("config", "pom.xml", "dep[0]")]
    new = [_ev("code", "App.java", "line:42")]
    result = merge_evidence(existing, new)
    assert len(result) == 2


def test_merge_evidence_key_collision_new_wins():
    existing = [_ev("config", "pom.xml", "dep[0]", detail="v1")]
    new = [_ev("config", "pom.xml", "dep[0]", detail="v2")]
    result = merge_evidence(existing, new)
    assert len(result) == 1
    assert result[0]["detail"] == "v2"


def test_merge_evidence_mixed_collision_and_new():
    ev_a = _ev("config", "pom.xml", "dep[0]", detail="old")
    ev_b = _ev("code", "App.java", "line:42")
    ev_a_updated = _ev("config", "pom.xml", "dep[0]", detail="new")
    ev_c = _ev("filename", "Dockerfile", "line:1")

    result = merge_evidence([ev_a, ev_b], [ev_a_updated, ev_c])
    assert len(result) == 3
    config_item = next(r for r in result if r["kind"] == "config")
    assert config_item["detail"] == "new"


def test_merge_evidence_empty_new_preserves_existing():
    existing = [_ev("config", "pom.xml", "dep[0]"), _ev("code", "App.java", "line:42")]
    result = merge_evidence(existing, [])
    assert len(result) == 2


# ---------------------------------------------------------------------------
# DB-level rescan semantics tests
# ---------------------------------------------------------------------------

@pytest.fixture
async def two_service_nodes(session):
    src = await upsert_node(
        session,
        NodeUpsertInput(id="svc:order-service", type="Service", name="order-service",
                        repo_id=None, metadata={}, aliases=[]),
    )
    tgt = await upsert_node(
        session,
        NodeUpsertInput(id="svc:payment-service", type="Service", name="payment-service",
                        repo_id=None, metadata={}, aliases=[]),
    )
    await session.commit()
    return src.id, tgt.id


async def test_first_seen_scan_id_immutable(session, two_service_nodes):
    """first_seen_scan_id must never change after initial creation."""
    src_id, tgt_id = two_service_nodes

    await upsert_edge(session, EdgeUpsertInput(
        source_id=src_id, target_id=tgt_id, type="CALLS",
        evidence=[_ev("code", "OrderClient.java", "line:10")],
        scan_id="scan-1",
    ))
    await session.commit()

    await upsert_edge(session, EdgeUpsertInput(
        source_id=src_id, target_id=tgt_id, type="CALLS",
        evidence=[_ev("config", "application.yml", "services.payment")],
        scan_id="scan-2",
    ))
    await session.commit()

    edge = await session.get(Edge, f"edge:{src_id}->{tgt_id}:CALLS")
    assert edge.first_seen_scan_id == "scan-1", (
        f"first_seen_scan_id was overwritten to {edge.first_seen_scan_id!r}"
    )
    assert edge.last_seen_scan_id == "scan-2"


async def test_last_seen_scan_id_updated(session, two_service_nodes):
    """last_seen_scan_id must be updated to the most recent scan."""
    src_id, tgt_id = two_service_nodes

    for scan_id in ("scan-1", "scan-2", "scan-3"):
        await upsert_edge(session, EdgeUpsertInput(
            source_id=src_id, target_id=tgt_id, type="CALLS",
            evidence=[_ev("code", "Client.java", "line:1")],
            scan_id=scan_id,
        ))
        await session.commit()

    edge = await session.get(Edge, f"edge:{src_id}->{tgt_id}:CALLS")
    assert edge.last_seen_scan_id == "scan-3"


async def test_confirmed_edge_survives_rescan(session, two_service_nodes):
    """A confirmed edge must retain its status after a rescan."""
    src_id, tgt_id = two_service_nodes

    await upsert_edge(session, EdgeUpsertInput(
        source_id=src_id, target_id=tgt_id, type="CALLS",
        evidence=[_ev("code", "Client.java", "line:1")],
        scan_id="scan-1",
    ))
    await session.commit()

    # Simulate curation: set status = confirmed
    edge = await session.get(Edge, f"edge:{src_id}->{tgt_id}:CALLS")
    edge.status = "confirmed"
    edge.curated_by = "alice"
    edge.curation_note = "Verified in code review"
    edge.curated_at = datetime.now(UTC)
    await session.commit()

    # Rescan re-discovers the edge
    await upsert_edge(session, EdgeUpsertInput(
        source_id=src_id, target_id=tgt_id, type="CALLS",
        evidence=[_ev("config", "application.yml", "services.payment")],
        scan_id="scan-2",
    ))
    await session.commit()

    edge = await session.get(Edge, f"edge:{src_id}->{tgt_id}:CALLS")
    assert edge.status == "confirmed", (
        f"Edge status was reset to {edge.status!r} — curation must survive rescans"
    )
    assert edge.curated_by == "alice"
    assert edge.curation_note == "Verified in code review"


async def test_rejected_edge_survives_rescan(session, two_service_nodes):
    """A rejected edge must retain its status and remain in DB after a rescan."""
    src_id, tgt_id = two_service_nodes

    await upsert_edge(session, EdgeUpsertInput(
        source_id=src_id, target_id=tgt_id, type="CALLS",
        evidence=[_ev("code", "Client.java", "line:1")],
        scan_id="scan-1",
    ))
    await session.commit()

    edge = await session.get(Edge, f"edge:{src_id}->{tgt_id}:CALLS")
    edge.status = "rejected"
    edge.curated_by = "bob"
    edge.curation_note = "False positive — test code only"
    await session.commit()

    await upsert_edge(session, EdgeUpsertInput(
        source_id=src_id, target_id=tgt_id, type="CALLS",
        evidence=[_ev("code", "Client.java", "line:1")],
        scan_id="scan-2",
    ))
    await session.commit()

    edge = await session.get(Edge, f"edge:{src_id}->{tgt_id}:CALLS")
    assert edge is not None, "Rejected edge must not be deleted on rescan"
    assert edge.status == "rejected"
    assert edge.curated_by == "bob"


async def test_confidence_promoted_by_rescan(session, two_service_nodes):
    """Adding medium evidence to a low-confidence edge promotes confidence."""
    src_id, tgt_id = two_service_nodes

    await upsert_edge(session, EdgeUpsertInput(
        source_id=src_id, target_id=tgt_id, type="CALLS",
        evidence=[_ev("code", "Client.java", "line:1", confidence="low")],
        scan_id="scan-1",
    ))
    await session.commit()

    edge = await session.get(Edge, f"edge:{src_id}->{tgt_id}:CALLS")
    assert edge.confidence == "low"

    await upsert_edge(session, EdgeUpsertInput(
        source_id=src_id, target_id=tgt_id, type="CALLS",
        evidence=[_ev("config", "application.yml", "services.payment", confidence="medium")],
        scan_id="scan-2",
    ))
    await session.commit()

    edge = await session.get(Edge, f"edge:{src_id}->{tgt_id}:CALLS")
    assert edge.confidence == "medium", (
        f"Expected confidence=medium after merge, got {edge.confidence!r}"
    )


async def test_confidence_promoted_to_high_by_two_medium(session, two_service_nodes):
    """Two medium evidence items must promote confidence to high."""
    src_id, tgt_id = two_service_nodes

    await upsert_edge(session, EdgeUpsertInput(
        source_id=src_id, target_id=tgt_id, type="CALLS",
        evidence=[_ev("code", "Client.java", "line:1", confidence="medium")],
        scan_id="scan-1",
    ))
    await session.commit()

    await upsert_edge(session, EdgeUpsertInput(
        source_id=src_id, target_id=tgt_id, type="CALLS",
        evidence=[_ev("config", "application.yml", "services.payment", confidence="medium")],
        scan_id="scan-2",
    ))
    await session.commit()

    edge = await session.get(Edge, f"edge:{src_id}->{tgt_id}:CALLS")
    assert edge.confidence == "high", (
        f"Two medium evidence items should yield confidence=high, got {edge.confidence!r}"
    )
    assert len(edge.evidence) == 2


async def test_evidence_grows_across_scans(session, two_service_nodes):
    """Evidence array must grow with distinct items across rescans."""
    src_id, tgt_id = two_service_nodes

    await upsert_edge(session, EdgeUpsertInput(
        source_id=src_id, target_id=tgt_id, type="CALLS",
        evidence=[_ev("code", "Client.java", "line:1")],
        scan_id="scan-1",
    ))
    await session.commit()

    await upsert_edge(session, EdgeUpsertInput(
        source_id=src_id, target_id=tgt_id, type="CALLS",
        evidence=[_ev("config", "pom.xml", "dep[0]")],
        scan_id="scan-2",
    ))
    await session.commit()

    edge = await session.get(Edge, f"edge:{src_id}->{tgt_id}:CALLS")
    assert len(edge.evidence) == 2, (
        f"Expected 2 distinct evidence items, got {len(edge.evidence)}"
    )


async def test_node_metadata_merge_on_rescan(session):
    """Node metadata must merge: existing keys preserved, new keys added, overlapping updated."""
    node_id = "svc:catalog-service"

    await upsert_node(session, NodeUpsertInput(
        id=node_id, type="Service", name="catalog-service",
        repo_id=None,
        metadata={"language": "Java", "framework": "Spring Boot", "port": 8080},
        aliases=[],
    ))
    await session.commit()

    await upsert_node(session, NodeUpsertInput(
        id=node_id, type="Service", name="catalog-service",
        repo_id=None,
        metadata={"language": "Java", "version": "17", "port": 8081},
        aliases=[],
    ))
    await session.commit()

    from archlens.db.models import Node
    node = await session.get(Node, node_id)
    meta = node.metadata_json
    assert meta["language"] == "Java"
    assert meta["framework"] == "Spring Boot", "Old key must be preserved"
    assert meta["version"] == "17", "New key must be added"
    assert meta["port"] == 8081, "Overlapping key: new value must win"
```

### 10.2 Export Validation Integration Tests

**File:** `apps/api/tests/integration/test_export_validation.py`

```python
"""
Integration tests for export endpoint correctness.

Tests cover:
- CSV structure: headers, quoting, evidence flattening
- JSON structure: valid array, no truncation, envelope format
- Filter passthrough: exported rows match filter criteria
- Large dataset: memory-stable streaming with 1000+ rows
"""
import csv
import io
import json
import re
import pytest

pytestmark = pytest.mark.integration

EDGE_CSV_HEADERS = {
    "id", "source_id", "target_id", "type", "confidence", "status",
    "evidence_count", "evidence_sources", "evidence_summary",
    "first_seen_scan_id", "last_seen_scan_id",
    "curation_note", "curated_by",
    "created_at", "updated_at",
}

NODE_CSV_HEADERS = {
    "id", "type", "name", "repo_id", "metadata_summary",
    "created_at", "updated_at",
}


@pytest.fixture
async def export_seed(session):
    """Seed 20 edges: 10 confirmed, 10 discovered, each with 3 evidence items."""
    # ... seed using upsert_node + upsert_edge ...
    pass  # Implementation details depend on session fixture from conftest.py


async def _collect_stream(stream) -> str:
    """Helper: collect an async iterator into a single string."""
    return "".join([chunk async for chunk in stream])


# ---------------------------------------------------------------------------
# CSV correctness
# ---------------------------------------------------------------------------

async def test_edges_csv_has_correct_headers(session, export_seed):
    from archlens.services.graph import export_edges_csv
    from archlens.schemas.graph import EdgeQueryParams

    text = await _collect_stream(
        export_edges_csv(session, EdgeQueryParams())
    )
    reader = csv.DictReader(io.StringIO(text))
    headers = set(reader.fieldnames or [])
    assert EDGE_CSV_HEADERS.issubset(headers), (
        f"Missing headers: {EDGE_CSV_HEADERS - headers}"
    )


async def test_edges_csv_evidence_count_correct(session, export_seed):
    from archlens.services.graph import export_edges_csv
    from archlens.schemas.graph import EdgeQueryParams

    text = await _collect_stream(
        export_edges_csv(session, EdgeQueryParams())
    )
    rows = list(csv.DictReader(io.StringIO(text)))
    for row in rows:
        # All seeded edges have 3 evidence items
        assert row["evidence_count"] == "3", (
            f"Edge {row['id']}: expected evidence_count=3, got {row['evidence_count']!r}"
        )


async def test_edges_csv_no_none_string(session, export_seed):
    """'None' must not appear in any CSV cell — use empty string instead."""
    from archlens.services.graph import export_edges_csv
    from archlens.schemas.graph import EdgeQueryParams

    text = await _collect_stream(
        export_edges_csv(session, EdgeQueryParams())
    )
    # Only check data rows (skip header)
    data_lines = text.split("\n")[1:]
    for i, line in enumerate(data_lines):
        if not line.strip():
            continue
        assert "None" not in line, (
            f"Row {i + 1} contains literal 'None': {line!r}"
        )


async def test_edges_csv_special_characters_quoted(session, session_factory):
    """Values with commas and quotes must be properly RFC 4180-quoted."""
    async with session_factory() as session:
        src = await upsert_node(session, NodeUpsertInput(
            id="svc:test-src", type="Service", name='Service, "Test"',
            repo_id=None, metadata={}, aliases=[],
        ))
        tgt = await upsert_node(session, NodeUpsertInput(
            id="svc:test-tgt", type="Service", name="Target",
            repo_id=None, metadata={}, aliases=[],
        ))
        edge = await upsert_edge(session, EdgeUpsertInput(
            source_id=src.id, target_id=tgt.id, type="CALLS",
            evidence=[{
                "kind": "code",
                "file": 'path/to/file with "quotes".java',
                "locator": "line:1",
                "confidence": "medium",
                "detail": "Contains, commas and \"quotes\"",
                "source_scan_id": "scan-x",
            }],
            scan_id="scan-x",
        ))
        await session.commit()

        from archlens.services.graph import export_edges_csv
        from archlens.schemas.graph import EdgeQueryParams

        text = await _collect_stream(
            export_edges_csv(session, EdgeQueryParams(source_id=src.id))
        )
        # csv.DictReader should parse without error — special chars handled
        rows = list(csv.DictReader(io.StringIO(text)))
        assert len(rows) == 1
        # The evidence_summary should contain the special chars, not be broken
        assert "quotes" in rows[0]["evidence_summary"]


# ---------------------------------------------------------------------------
# JSON correctness
# ---------------------------------------------------------------------------

async def test_edges_json_is_valid(session, export_seed):
    from archlens.services.graph import export_edges_json
    from archlens.schemas.graph import EdgeQueryParams

    text = await _collect_stream(
        export_edges_json(session, EdgeQueryParams())
    )
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        pytest.fail(f"Export produced invalid JSON: {exc}\nOutput: {text[:500]}")

    assert "edges" in payload or isinstance(payload, list), (
        "JSON export must produce an array or envelope with 'edges' key"
    )


async def test_edges_json_envelope_fields(session, export_seed):
    from archlens.services.graph import export_edges_json
    from archlens.schemas.graph import EdgeQueryParams

    text = await _collect_stream(
        export_edges_json(session, EdgeQueryParams())
    )
    payload = json.loads(text)
    assert "truncated" in payload, "Envelope must include 'truncated' field"
    assert payload["truncated"] is False


async def test_edges_json_each_item_has_required_fields(session, export_seed):
    from archlens.services.graph import export_edges_json
    from archlens.schemas.graph import EdgeQueryParams

    text = await _collect_stream(
        export_edges_json(session, EdgeQueryParams())
    )
    payload = json.loads(text)
    edges = payload.get("edges", payload if isinstance(payload, list) else [])
    required = {"id", "source_id", "target_id", "type", "confidence", "status", "evidence_count"}
    for edge in edges:
        missing = required - set(edge.keys())
        assert not missing, f"Edge {edge.get('id')} missing fields: {missing}"


# ---------------------------------------------------------------------------
# Filter passthrough
# ---------------------------------------------------------------------------

async def test_export_edges_filter_by_status(session, export_seed):
    """Exporting with status=confirmed must return only confirmed edges."""
    from archlens.services.graph import export_edges_csv
    from archlens.schemas.graph import EdgeQueryParams

    text = await _collect_stream(
        export_edges_csv(session, EdgeQueryParams(status="confirmed"))
    )
    rows = list(csv.DictReader(io.StringIO(text)))
    assert len(rows) == 10, f"Expected 10 confirmed edges, got {len(rows)}"
    for row in rows:
        assert row["status"] == "confirmed"


async def test_export_nodes_filter_by_type(session, export_seed):
    """Exporting nodes with type=Service must return only Service nodes."""
    from archlens.services.graph import export_nodes_csv
    from archlens.schemas.graph import NodeQueryParams

    text = await _collect_stream(
        export_nodes_csv(session, NodeQueryParams(type="Service"))
    )
    rows = list(csv.DictReader(io.StringIO(text)))
    for row in rows:
        assert row["type"] == "Service"


# ---------------------------------------------------------------------------
# Filename conventions
# ---------------------------------------------------------------------------

FILENAME_RE = re.compile(
    r"archlens_(edges|nodes|graph)_\d{8}_\d{6}\.(csv|json)"
)

def test_export_filename_format(client, auth_headers):
    """Content-Disposition filename must match archlens_<resource>_<date>_<time>.<ext>"""
    resp = client.get("/api/v1/export/edges?format=csv", headers=auth_headers)
    assert resp.status_code == 200
    disposition = resp.headers.get("content-disposition", "")
    assert FILENAME_RE.search(disposition), (
        f"Unexpected filename in Content-Disposition: {disposition!r}"
    )
```

### 10.3 Performance Regression Tests

**File:** `apps/api/tests/integration/test_graph_performance.py`

(Full implementation shown in §9 above. Summary of assertions:)

| Test | Metric | Threshold |
|---|---|---|
| `test_subgraph_query_time` | `query_subgraph()` wall time (200 nodes, depth=2) | <500 ms |
| `test_subgraph_serialization_time` | `model_dump_json()` + payload size | <200 ms, <300 KB |
| `test_export_edges_csv_performance` | Stream 3 000 edges | <5 s, <50 MB peak |
| `test_neighbor_expansion_depth3` | Depth-3 from 50-connection hub | <300 ms |
| `test_node_search_performance` | ILIKE across 200 nodes | <100 ms |

**Run with:**
```bash
cd apps/api
pytest tests/integration/test_graph_performance.py -v -m integration
```

Performance tests are marked `@pytest.mark.integration` and excluded from the default `pnpm api:test` run. Run them explicitly in the CI performance gate or locally before merging performance-related changes.

### 10.4 Error Handling Tests

Verify error format consistency. Add to `apps/api/tests/api/test_error_format.py` (or extend existing):

```python
import pytest

ERROR_ENVELOPE_KEYS = {"code", "message", "details", "request_id"}

def assert_error_envelope(response_json: dict) -> None:
    assert "error" in response_json, f"Missing 'error' key: {response_json}"
    err = response_json["error"]
    missing = ERROR_ENVELOPE_KEYS - set(err.keys())
    assert not missing, f"Error envelope missing keys: {missing}. Got: {err}"
    assert isinstance(err["request_id"], str) and err["request_id"], (
        "request_id must be a non-empty string"
    )


def test_node_not_found_error_format(client, auth_headers):
    resp = client.get("/api/v1/nodes/nonexistent-id", headers=auth_headers)
    assert resp.status_code == 404
    body = resp.json()
    assert_error_envelope(body)
    assert body["error"]["code"] == "NODE_NOT_FOUND"


def test_edge_not_found_error_format(client, auth_headers):
    resp = client.get("/api/v1/edges/nonexistent-id", headers=auth_headers)
    assert resp.status_code == 404
    body = resp.json()
    assert_error_envelope(body)
    assert body["error"]["code"] == "EDGE_NOT_FOUND"


def test_invalid_filter_error_format(client, auth_headers):
    resp = client.get("/api/v1/edges?confidence=extreme", headers=auth_headers)
    assert resp.status_code == 400
    body = resp.json()
    assert_error_envelope(body)
    assert body["error"]["code"] == "INVALID_FILTER"
    assert "confidence" in body["error"]["details"].get("field", "")


def test_unauthorized_error_format(client):
    resp = client.get("/api/v1/nodes")  # no auth header
    assert resp.status_code == 401
    body = resp.json()
    assert_error_envelope(body)
    assert body["error"]["code"] == "UNAUTHORIZED"
```

---

## 11. Implementation Sequence

Tasks are ordered to minimize risk. Database-level changes come first (can be rolled back via migration); API contract changes come next (backwards-compatible additions); tests come last (verify each change).

| Step | Task | Files Changed | Verification |
|---|---|---|---|
| 1 | Run `EXPLAIN ANALYZE` on hot queries against local seed | None | Identify seq scans |
| 2 | Add composite indexes migration (if needed) | `alembic/versions/<hash>_add_composite_indexes.py`, `db/models.py` | `alembic upgrade head`, re-run EXPLAIN |
| 3 | Add `ANALYZE` call to post-seed test fixture | `tests/conftest.py` | Test data statistics current |
| 4 | Add `GZipMiddleware` to app factory | `main.py` | `curl -H 'Accept-Encoding: gzip' /api/v1/graph` returns compressed response |
| 5 | Add `evidence_count`, `evidence_preview`, `include_evidence` to `EdgeOut` / `EdgeQueryParams` | `schemas/graph.py` | `pnpm api:lint` passes |
| 6 | Add `max_nodes` + `truncated` + `total_nodes_matched` to `SubgraphResponse` / `GraphQueryParams` | `schemas/graph.py` | Schema tests pass |
| 7 | Update `list_edges` to use `EdgeOut.from_orm_truncated` | `services/graph.py` | Unit test: evidence=None when include_evidence=False |
| 8 | Update `query_subgraph` with max_nodes cap and truncation flag | `services/graph.py` | Unit test: truncated=True when >max_nodes nodes match |
| 9 | Wire `include_evidence` + `max_nodes` into route handlers | `routes/graph.py` | `pnpm api:test` passes |
| 10 | Add `sort_by` + `sort_dir` to `EdgeQueryParams` / `NodeQueryParams` | `schemas/graph.py`, `services/graph.py` | List endpoints return sorted results |
| 11 | Fix export stream error handling (§6.3) | `services/graph.py` | Error logged; truncated sentinel in JSON |
| 12 | Add filter passthrough gaps (§5.2): `q` to export_nodes, `scan_id` to export_edges | `routes/graph.py`, `services/graph.py` | Export filter tests pass |
| 13 | Refactor export generators to use `stream_scalars` (§7.4) | `services/graph.py` | Memory test <50 MB |
| 14 | Write `test_rescan_semantics.py` | `tests/integration/test_rescan_semantics.py` | All 9 scenarios green |
| 15 | Write `test_export_validation.py` | `tests/integration/test_export_validation.py` | All format and filter tests green |
| 16 | Write `test_graph_performance.py` seed fixtures + timing tests | `tests/integration/test_graph_performance.py` | All timing assertions pass on dev hardware |
| 17 | Write / extend `test_error_format.py` | `tests/api/test_error_format.py` | All 4 error codes verified |
| 18 | Run `pnpm api:test` + `pnpm api:lint` | All | Clean |
| 19 | Run `mypy src/` in `apps/api` | All | Zero type errors introduced |
| 20 | Update `SubgraphResponse` consumer in frontend (`features/graph`) | `apps/web/src/features/graph/` | `pnpm web:lint`, `pnpm web:test` pass |
| 21 | Manual browser timing test: seed 200 nodes, open graph, measure DevTools Network tab | None | <3 s from request start to graph fully rendered |

---

*End of Phase 3 Stream D implementation plan.*
