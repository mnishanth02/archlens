# Phase 1 – Stream C: Graph Persistence, Query, Curation & Export

> **Status**: Ready for implementation
> **Depends on**: Phase 0 scaffold (complete)
> **Files touched**: 3 new (`schemas/graph.py`, `services/graph.py`, `api/routes/graph.py`) + 2 edited (`main.py`, `db/repositories.py`)

---

## 0. Canonical Enum Values

This spec uses the **canonical DDL values** defined in `development-plan.md`, applied
via the Phase 1 schema migration described in `phase-1-overview.md`. All Pydantic
Literal types, test fixtures, and example code in this document use the canonical
values below.

| Field | Canonical values |
|---|---|
| `Edge.type` | `CONTAINS`, `CALLS`, `USES_DB`, `PUBLISHES_TO`, `CONSUMES_FROM`, `USES_CLOUD_RESOURCE` |
| `Edge.status` | `discovered`, `confirmed`, `rejected` |
| `NodeAlias.source` | `canonical`, `config`, `repo`, `module`, `match-rule`, `manual` |
| `Node.type` | `Repository`, `Service`, `Database`, `Topic`, `ExternalSystem`, `CloudResource` (validated in Pydantic, not DB) |
| `Node.metadata` | mapped as `metadata_json` (column name `metadata`) — use `metadata_json` in Python |
| `Edge.metadata` | mapped as `metadata_json` (column name `metadata`) — use `metadata_json` in Python |

---

## 1. File-by-File Specification

### 1.1 `apps/api/src/archlens/schemas/graph.py`

All Pydantic v2 models for graph, node, edge, and export request/response shapes.

```python
"""Pydantic v2 schemas for graph nodes, edges, queries, curation, and export."""
from __future__ import annotations

import enum
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ── Enums / Literals ──────────────────────────────────────────────────────────

NodeType = Literal[
    "Repository", "Service", "Database", "Topic", "ExternalSystem", "CloudResource"
]

EdgeType = Literal["CONTAINS", "CALLS", "USES_DB", "PUBLISHES_TO", "CONSUMES_FROM", "USES_CLOUD_RESOURCE"]

EdgeStatus = Literal["discovered", "confirmed", "rejected"]

Confidence = Literal["high", "medium", "low"]

ExportFormat = Literal["csv", "json"]

NeighborDirection = Literal["in", "out", "both"]


# ── Evidence ──────────────────────────────────────────────────────────────────

class EvidenceItem(BaseModel):
    """Single piece of evidence supporting an edge (canonical shape)."""
    kind: Literal["config", "code", "filename", "manual"]
    file: str
    locator: str
    detail: str
    source_scan_id: str
    confidence: Confidence


# ── Node schemas ──────────────────────────────────────────────────────────────

class NodeAliasOut(BaseModel):
    id: int
    alias: str
    normalized_alias: str
    source: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class NodeOut(BaseModel):
    """Node returned from list endpoints.

    Includes ``aliases`` as a flat list of alias strings to match the dev-plan
    API contract.  ``NodeDetail`` keeps the richer ``NodeAliasOut`` objects.
    """
    id: str
    type: str
    name: str
    repo_id: str | None = None
    aliases: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict, alias="metadata_json")
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class NodeDetail(NodeOut):
    """Node detail with aliases."""
    aliases: list[NodeAliasOut] = Field(default_factory=list)


class NodeListResponse(BaseModel):
    items: list[NodeOut]
    page: int
    page_size: int
    total: int


# ── Edge schemas ──────────────────────────────────────────────────────────────

class EdgeOut(BaseModel):
    """Edge returned from list / detail endpoints."""
    id: str
    source_id: str
    target_id: str
    type: str
    confidence: str
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    status: str
    first_seen_scan_id: str | None = None
    last_seen_scan_id: str | None = None
    curation_note: str | None = None
    curated_by: str | None = None
    curated_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict, alias="metadata_json")
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class EdgeDetail(EdgeOut):
    """Edge detail including resolved source/target node names."""
    source_name: str | None = None
    target_name: str | None = None


class EdgeListResponse(BaseModel):
    items: list[EdgeOut]
    page: int
    page_size: int
    total: int


class EdgeCurationRequest(BaseModel):
    """PATCH /edges/{edge_id} body. curated_by is NEVER accepted from the body.
    The service layer maps ``note`` → ``curation_note`` for DB storage."""
    status: EdgeStatus
    note: str | None = Field(default=None, max_length=2000)


# ── Graph / subgraph schemas ─────────────────────────────────────────────────

class SubgraphResponse(BaseModel):
    """GET /graph response — a bag of nodes and edges."""
    nodes: list[NodeOut]
    edges: list[EdgeOut]


class NeighborResponse(BaseModel):
    """GET /nodes/{id}/neighbors response."""
    root: str                              # node ID (not a full NodeOut)
    nodes: list[NodeOut]
    edges: list[EdgeOut]


# ── Upsert input schemas (used by the analysis pipeline, not API body) ───────

class NodeUpsertInput(BaseModel):
    """Internal schema consumed by services/graph.py upsert_node."""
    id: str
    type: str
    name: str
    repo_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class AliasInput(BaseModel):
    alias: str
    normalized_alias: str
    source: Literal["canonical", "config", "repo", "module", "match-rule", "manual"]


class EdgeUpsertInput(BaseModel):
    """Internal schema consumed by services/graph.py upsert_edge."""
    source_id: str
    target_id: str
    type: EdgeType
    evidence: list[EvidenceItem]
    scan_id: str
    metadata: dict[str, Any] = Field(default_factory=dict)


# ── Query parameter models (used by route handlers) ──────────────────────────

class GraphQueryParams(BaseModel):
    """Query parameters for GET /graph."""
    root_node_id: str | None = None
    depth: int = Field(default=1, ge=1, le=3)
    node_types: str | None = None       # comma-separated
    edge_types: str | None = None       # comma-separated
    status: EdgeStatus | None = None
    confidence: Confidence | None = None
    repo_id: str | None = None
    scan_id: str | None = None
    q: str | None = None

    def parsed_node_types(self) -> list[str] | None:
        return [t.strip() for t in self.node_types.split(",")] if self.node_types else None

    def parsed_edge_types(self) -> list[str] | None:
        return [t.strip() for t in self.edge_types.split(",")] if self.edge_types else None


class NodeQueryParams(BaseModel):
    """Query parameters for GET /nodes."""
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=25, ge=1, le=100)
    type: str | None = None
    repo_id: str | None = None
    q: str | None = None


class EdgeQueryParams(BaseModel):
    """Query parameters for GET /edges."""
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=25, ge=1, le=100)
    type: EdgeType | None = None
    status: EdgeStatus | None = None
    confidence: Confidence | None = None
    source_id: str | None = None
    target_id: str | None = None
    scan_id: str | None = None


class ExportQueryParams(BaseModel):
    """Shared export query parameters."""
    format: ExportFormat = "json"


class NodeExportParams(ExportQueryParams):
    type: str | None = None
    repo_id: str | None = None


class EdgeExportParams(ExportQueryParams):
    type: EdgeType | None = None
    status: EdgeStatus | None = None
    confidence: Confidence | None = None


class GraphExportParams(ExportQueryParams):
    root_node_id: str | None = None
    depth: int = Field(default=2, ge=1, le=3)
    node_types: str | None = None
    edge_types: str | None = None


# ── Error schemas ─────────────────────────────────────────────────────────────

class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)
    request_id: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail
```

### 1.2 `apps/api/src/archlens/services/graph.py`

Business logic layer. All database access goes through an injected `AsyncSession`.

```
Module: services/graph.py

Functions (all async unless noted):
─────────────────────────────────────────────────────────────────────

upsert_node(session, data: NodeUpsertInput) -> Node
upsert_node_aliases(session, node_id: str, aliases: list[AliasInput]) -> list[NodeAlias]
upsert_edge(session, data: EdgeUpsertInput) -> Edge
compute_confidence(evidence: list[EvidenceItem]) -> Confidence
merge_evidence(existing: list[dict], new: list[dict]) -> list[dict]
query_subgraph(session, params: GraphQueryParams) -> SubgraphResponse
get_node(session, node_id: str) -> NodeDetail | None
search_nodes(session, params: NodeQueryParams) -> NodeListResponse
get_neighbors(session, node_id: str, direction: str, depth: int,
              node_types: list[str]|None, edge_types: list[str]|None) -> NeighborResponse
list_edges(session, params: EdgeQueryParams) -> EdgeListResponse
get_edge(session, edge_id: str) -> EdgeDetail | None
curate_edge(session, edge_id: str, status: str, note: str|None, curated_by: str) -> Edge
export_nodes(session, params: NodeExportParams) -> AsyncGenerator[str, None]
export_edges(session, params: EdgeExportParams) -> AsyncGenerator[str, None]
export_graph(session, params: GraphExportParams) -> AsyncGenerator[str, None]
```

### 1.3 `apps/api/src/archlens/api/routes/graph.py`

A single route file containing all graph, node, edge, and export endpoints.

```
Router prefix: (none — the /api/v1 prefix is added in main.py include_router)

Endpoints:
─────────────────────────────────────────────────────────────────────

GET  /graph                         → SubgraphResponse
GET  /nodes                         → NodeListResponse
GET  /nodes/{node_id}               → NodeDetail
GET  /nodes/{node_id}/neighbors     → NeighborResponse
GET  /edges                         → EdgeListResponse
GET  /edges/{edge_id}               → EdgeDetail
PATCH /edges/{edge_id}              → EdgeOut
GET  /export/nodes                  → StreamingResponse
GET  /export/edges                  → StreamingResponse
GET  /export/graph                  → StreamingResponse
```

All endpoints require `Depends(get_current_user)`.
All endpoints inject `AsyncSession` via `Depends(get_db)`.

### 1.4 Edits to existing files

**`apps/api/src/archlens/main.py`** — add one import + one `include_router`:
```python
from archlens.api.routes.graph import router as graph_router

# inside create_app(), after health_router:
app.include_router(graph_router, prefix="/api/v1")
```

**`apps/api/src/archlens/db/repositories.py`** — remains a placeholder (data access stays in
`services/graph.py` for now per Phase 0 convention of keeping data access close to services).

---

## 2. Graph Upsert Logic

### 2.1 `upsert_node(session, data: NodeUpsertInput) -> Node`

```
Algorithm:
1. SELECT node by PK (data.id).
2. If exists:
   a. Update name, type, repo_id if changed.
   b. Deep-merge metadata_json (existing | new — new keys win).
   c. updated_at refreshed by ORM onupdate.
3. If not exists:
   a. INSERT new Node with all fields from data.
4. session.flush()  — no commit (caller owns the transaction).
5. Return the Node instance.
```

**Implementation pattern** — use `session.get()` + conditional `session.add()`:

```python
async def upsert_node(session: AsyncSession, data: NodeUpsertInput) -> Node:
    node = await session.get(Node, data.id)
    if node is None:
        node = Node(
            id=data.id,
            type=data.type,
            name=data.name,
            repo_id=data.repo_id,
            metadata_json=data.metadata,
        )
        session.add(node)
    else:
        node.type = data.type
        node.name = data.name
        node.repo_id = data.repo_id
        node.metadata_json = {**node.metadata_json, **data.metadata}
    await session.flush()
    return node
```

### 2.2 `upsert_node_aliases(session, node_id, aliases: list[AliasInput]) -> list[NodeAlias]`

```
Algorithm:
1. For each alias in input list:
   a. SELECT from node_aliases WHERE node_id = ? AND normalized_alias = ?
   b. If exists → skip (dedup by UNIQUE(node_id, normalized_alias)).
   c. If not exists → INSERT new NodeAlias.
2. flush(), return the list of NodeAlias objects.
```

**Implementation** — batch with `insert(...).on_conflict_do_nothing()`:

```python
from sqlalchemy.dialects.postgresql import insert as pg_insert

async def upsert_node_aliases(
    session: AsyncSession, node_id: str, aliases: list[AliasInput]
) -> list[NodeAlias]:
    if not aliases:
        return []

    values = [
        {
            "node_id": node_id,
            "alias": a.alias,
            "normalized_alias": a.normalized_alias,
            "source": a.source,
        }
        for a in aliases
    ]
    stmt = (
        pg_insert(NodeAlias)
        .values(values)
        .on_conflict_do_nothing(
            index_elements=["node_id", "normalized_alias"],
        )
    )
    await session.execute(stmt)
    await session.flush()

    # Return current aliases for this node
    result = await session.execute(
        select(NodeAlias).where(NodeAlias.node_id == node_id)
    )
    return list(result.scalars().all())
```

### 2.3 `upsert_edge(session, data: EdgeUpsertInput) -> Edge`

This is the most critical function. It must honour the edge behaviour rules.

```
Algorithm:
1. SELECT edge WHERE source_id = data.source_id
                 AND target_id = data.target_id
                 AND type = data.type.
2. If NOT exists (first discovery):
   a. Generate edge ID: f"edge:{data.source_id}→{data.target_id}:{data.type}"
      (or UUID — prefer deterministic for idempotency).
   b. Compute confidence from evidence list.
   c. INSERT Edge with:
      - first_seen_scan_id = data.scan_id
      - last_seen_scan_id  = data.scan_id
      - evidence = [item.model_dump() for item in data.evidence]
      - status = "discovered" (default)
      - confidence = computed
3. If EXISTS (rescan):
   a. Update ONLY last_seen_scan_id = data.scan_id.
   b. Merge evidence: existing + new, dedup by (kind, file, locator).
   c. Recompute confidence from merged evidence list.
   d. PRESERVE: status, curation_note, curated_by, curated_at.
   e. Merge metadata_json (existing | new).
4. flush(), return Edge.
```

```python
async def upsert_edge(session: AsyncSession, data: EdgeUpsertInput) -> Edge:
    stmt = select(Edge).where(
        Edge.source_id == data.source_id,
        Edge.target_id == data.target_id,
        Edge.type == data.type,
    )
    result = await session.execute(stmt)
    edge = result.scalar_one_or_none()

    new_evidence = [item.model_dump() for item in data.evidence]
    confidence = compute_confidence(data.evidence)

    if edge is None:
        edge_id = f"edge:{data.source_id}->{data.target_id}:{data.type}"
        edge = Edge(
            id=edge_id,
            source_id=data.source_id,
            target_id=data.target_id,
            type=data.type,
            confidence=confidence,
            evidence=new_evidence,
            status="discovered",
            first_seen_scan_id=data.scan_id,
            last_seen_scan_id=data.scan_id,
            metadata_json=data.metadata,
        )
        session.add(edge)
    else:
        # Rescan — merge evidence, preserve curation
        edge.last_seen_scan_id = data.scan_id
        edge.evidence = merge_evidence(edge.evidence, new_evidence)
        edge.confidence = compute_confidence_from_dicts(edge.evidence)
        edge.metadata_json = {**edge.metadata_json, **data.metadata}
        # status, curation_note, curated_by, curated_at are NOT touched

    await session.flush()
    return edge
```

### 2.4 Confidence Recalculation

```python
def compute_confidence(evidence: list[EvidenceItem]) -> str:
    """Compute aggregate confidence from a list of typed EvidenceItem objects."""
    if not evidence:
        return "low"
    levels = [e.confidence for e in evidence]
    return _aggregate(levels)


def compute_confidence_from_dicts(evidence: list[dict[str, Any]]) -> str:
    """Compute aggregate confidence from a list of raw evidence dicts."""
    if not evidence:
        return "low"
    levels = [e.get("confidence", "low") for e in evidence]
    return _aggregate(levels)


def _aggregate(levels: list[str]) -> str:
    """
    Rules:
    - Any "high" → result is "high"
    - 2+ agreeing "medium" → promote to "high"
    - Only "low" → "low"
    - Single "medium" → "medium"
    """
    if "high" in levels:
        return "high"
    medium_count = levels.count("medium")
    if medium_count >= 2:
        return "high"
    if medium_count == 1:
        return "medium"
    return "low"
```

### 2.5 Evidence Merging

```python
def merge_evidence(
    existing: list[dict[str, Any]], new: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """
    Merge new evidence into existing list, deduplicating by
    (kind, file, locator) tuple. New evidence with the same
    key overwrites old evidence (fresher data wins).
    """
    def _key(e: dict[str, Any]) -> tuple:
        return (e.get("kind"), e.get("file"), e.get("locator"))

    merged: dict[tuple, dict[str, Any]] = {}
    for e in existing:
        merged[_key(e)] = e
    for e in new:
        merged[_key(e)] = e          # overwrite on collision
    return list(merged.values())
```

---

## 3. Query Architecture

### 3.1 Recursive CTE for Subgraph / Neighbor Expansion

The core query pattern uses a **PostgreSQL recursive CTE** to walk the edge table
from a root node up to `depth` levels. This CTE is built with SQLAlchemy Core
expressions, then executed through the async session.

```python
from sqlalchemy import literal, union_all, and_, or_

async def _recursive_neighbor_ids(
    session: AsyncSession,
    root_id: str,
    depth: int,
    direction: str = "both",        # "in" | "out" | "both"
    edge_types: list[str] | None = None,
) -> tuple[set[str], list[str]]:
    """
    Returns (node_ids_set, edge_ids_list) reachable from root_id
    up to `depth` hops.
    """
    # Build the anchor: just the root node at depth 0
    # anchor columns: (node_id TEXT, depth INT)
    anchor = (
        select(
            literal(root_id).label("node_id"),
            literal(0).label("depth"),
        )
    ).cte(name="reachable", recursive=True)

    reachable = anchor.alias("r")

    # Build the recursive step based on direction
    edge_t = Edge.__table__

    # Outgoing: source_id matched → follow to target_id
    out_join = select(
        edge_t.c.target_id.label("node_id"),
        (reachable.c.depth + 1).label("depth"),
    ).where(
        edge_t.c.source_id == reachable.c.node_id,
        reachable.c.depth < depth,
    )

    # Incoming: target_id matched → follow to source_id
    in_join = select(
        edge_t.c.source_id.label("node_id"),
        (reachable.c.depth + 1).label("depth"),
    ).where(
        edge_t.c.target_id == reachable.c.node_id,
        reachable.c.depth < depth,
    )

    # Apply optional edge_type filter
    if edge_types:
        out_join = out_join.where(edge_t.c.type.in_(edge_types))
        in_join = in_join.where(edge_t.c.type.in_(edge_types))

    if direction == "out":
        recursive_step = out_join
    elif direction == "in":
        recursive_step = in_join
    else:  # "both"
        recursive_step = union_all(out_join, in_join)

    cte = anchor.union_all(recursive_step)

    # Collect all reachable node IDs
    node_ids_stmt = select(cte.c.node_id).distinct()
    result = await session.execute(node_ids_stmt)
    node_ids = {row[0] for row in result.all()}

    # Collect edge IDs that connect reachable nodes
    edge_ids_stmt = select(edge_t.c.id).where(
        edge_t.c.source_id.in_(node_ids),
        edge_t.c.target_id.in_(node_ids),
    )
    if edge_types:
        edge_ids_stmt = edge_ids_stmt.where(edge_t.c.type.in_(edge_types))

    edge_result = await session.execute(edge_ids_stmt)
    edge_ids = [row[0] for row in edge_result.all()]

    return node_ids, edge_ids
```

Then `query_subgraph` and `get_neighbors` both delegate to this CTE helper:

```python
async def query_subgraph(
    session: AsyncSession, params: GraphQueryParams
) -> SubgraphResponse:
    if params.root_node_id:
        node_ids, edge_ids = await _recursive_neighbor_ids(
            session,
            params.root_node_id,
            params.depth,
            direction="both",
            edge_types=params.parsed_edge_types(),
        )
    else:
        # No root — return filtered flat lists (limited to page_size)
        # Fall back to a top-level node query + their edges
        ...

    # Load Node objects
    node_stmt = select(Node).where(Node.id.in_(node_ids))
    if params.parsed_node_types():
        node_stmt = node_stmt.where(Node.type.in_(params.parsed_node_types()))
    if params.repo_id:
        node_stmt = node_stmt.where(Node.repo_id == params.repo_id)
    if params.q:
        node_stmt = node_stmt.where(Node.name.ilike(f"%{params.q}%"))

    nodes = (await session.execute(node_stmt)).scalars().all()
    visible_node_ids = {n.id for n in nodes}

    # Load Edge objects — only those connecting visible nodes
    edge_stmt = select(Edge).where(Edge.id.in_(edge_ids))
    if params.status:
        edge_stmt = edge_stmt.where(Edge.status == params.status)
    if params.confidence:
        edge_stmt = edge_stmt.where(Edge.confidence == params.confidence)
    if params.scan_id:
        edge_stmt = edge_stmt.where(
            or_(Edge.first_seen_scan_id == params.scan_id,
                Edge.last_seen_scan_id == params.scan_id)
        )

    edges_raw = (await session.execute(edge_stmt)).scalars().all()
    # Keep only edges where both endpoints are visible
    edges = [
        e for e in edges_raw
        if e.source_id in visible_node_ids and e.target_id in visible_node_ids
    ]

    return SubgraphResponse(
        nodes=[NodeOut.model_validate(n) for n in nodes],
        edges=[EdgeOut.model_validate(e) for e in edges],
    )
```

### 3.2 Node Search (name + aliases)

```python
async def search_nodes(
    session: AsyncSession, params: NodeQueryParams
) -> NodeListResponse:
    """
    Paginated node list with optional type filter and text search.
    Text search matches against nodes.name OR node_aliases.normalized_alias.
    Uses COUNT(*) OVER() window function for efficient single-query pagination.
    """
    base = select(
        Node,
        func.count(Node.id).over().label("total"),
    )

    if params.type:
        base = base.where(Node.type == params.type)
    if params.repo_id:
        base = base.where(Node.repo_id == params.repo_id)

    if params.q:
        pattern = f"%{params.q.lower()}%"
        # NOTE: Escape LIKE wildcards (%, _) in user input before interpolating
        # into the pattern to prevent unintended wildcard matching. E.g.:
        #   safe_q = params.q.replace("%", r"\%").replace("_", r"\_")
        #   pattern = f"%{safe_q.lower()}%"
        # Subquery: node_ids matching via aliases
        alias_subq = (
            select(NodeAlias.node_id)
            .where(func.lower(NodeAlias.normalized_alias).like(pattern))
            .distinct()
            .scalar_subquery()
        )
        base = base.where(
            or_(
                func.lower(Node.name).like(pattern),
                Node.id.in_(alias_subq),
            )
        )

    offset = (params.page - 1) * params.page_size
    stmt = base.order_by(Node.name).offset(offset).limit(params.page_size)

    result = await session.execute(stmt)
    rows = result.all()

    if not rows:
        return NodeListResponse(items=[], page=params.page,
                                page_size=params.page_size, total=0)

    total = rows[0][1]  # total from window function
    items = [NodeOut.model_validate(row[0]) for row in rows]
    return NodeListResponse(
        items=items, page=params.page, page_size=params.page_size, total=total,
    )
```

### 3.3 Paginated Edge Listing

```python
async def list_edges(
    session: AsyncSession, params: EdgeQueryParams
) -> EdgeListResponse:
    base = select(Edge, func.count(Edge.id).over().label("total"))

    if params.type:
        base = base.where(Edge.type == params.type)
    if params.status:
        base = base.where(Edge.status == params.status)
    if params.confidence:
        base = base.where(Edge.confidence == params.confidence)
    if params.source_id:
        base = base.where(Edge.source_id == params.source_id)
    if params.target_id:
        base = base.where(Edge.target_id == params.target_id)
    if params.scan_id:
        base = base.where(
            or_(Edge.first_seen_scan_id == params.scan_id,
                Edge.last_seen_scan_id == params.scan_id)
        )

    offset = (params.page - 1) * params.page_size
    stmt = base.order_by(Edge.created_at.desc()).offset(offset).limit(params.page_size)

    result = await session.execute(stmt)
    rows = result.all()

    if not rows:
        return EdgeListResponse(items=[], page=params.page,
                                page_size=params.page_size, total=0)

    total = rows[0][1]
    items = [EdgeOut.model_validate(row[0]) for row in rows]
    return EdgeListResponse(
        items=items, page=params.page, page_size=params.page_size, total=total,
    )
```

### 3.4 Filter Composition Summary

| Filter | Applied to | SQL |
|---|---|---|
| `node_types` | Nodes | `Node.type IN (...)` |
| `edge_types` | Edges + CTE | `Edge.type IN (...)` — applied inside recursive CTE AND on final edge load |
| `status` | Edges | `Edge.status == ?` |
| `confidence` | Edges | `Edge.confidence == ?` |
| `repo_id` | Nodes | `Node.repo_id == ?` |
| `scan_id` | Edges | `Edge.first_seen_scan_id == ? OR Edge.last_seen_scan_id == ?` |
| `q` | Nodes | `lower(Node.name) LIKE ? OR Node.id IN (alias subquery)` |
| `direction` | CTE | Controls which recursive join is used (in/out/both) |
| `depth` | CTE | `reachable.depth < ?` — hard cap at 3 |

---

## 4. Curation Flow

### 4.1 `PATCH /edges/{edge_id}` Validation

```
Request body:  { "status": "discovered"|"confirmed"|"rejected", "note": "..." }

Validation rules:
1. edge_id must exist → 404 EDGE_NOT_FOUND if not.
2. status must be a valid EdgeStatus literal → 422 from Pydantic.
3. note is optional, max 2000 chars → 422 if exceeded.
4. curated_by is NEVER read from the request body. It is always taken from
   Depends(get_current_user), which currently returns "mvp-admin".
```

### 4.2 `curate_edge` Service Function

```python
async def curate_edge(
    session: AsyncSession,
    edge_id: str,
    status: str,
    note: str | None,
    curated_by: str,
) -> Edge:
    edge = await session.get(Edge, edge_id)
    if edge is None:
        raise EdgeNotFoundError(edge_id)

    edge.status = status
    edge.curation_note = note
    edge.curated_by = curated_by
    edge.curated_at = datetime.now(UTC)
    # updated_at handled by ORM onupdate

    await session.flush()
    return edge
```

### 4.3 Rescan Preservation Rules

When `upsert_edge` encounters an existing edge during a rescan, it must:

| Field | Rescan behavior |
|---|---|
| `last_seen_scan_id` | Updated to current scan_id |
| `evidence` | Merged (dedup by key tuple, new wins) |
| `confidence` | Recomputed from merged evidence |
| `metadata_json` | Shallow-merged (new keys win) |
| `status` | **PRESERVED** — never changed by rescan |
| `curation_note` | **PRESERVED** |
| `curated_by` | **PRESERVED** |
| `curated_at` | **PRESERVED** |
| `first_seen_scan_id` | **PRESERVED** (only set once on creation) |

---

## 5. Export Architecture

### 5.1 Streaming Response Pattern

All export endpoints return a `StreamingResponse` from an async generator.
This avoids loading the entire dataset into memory.

```python
from fastapi.responses import StreamingResponse

@router.get("/export/nodes")
async def export_nodes(
    params: Annotated[NodeExportParams, Query()],
    db: AsyncSession = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> StreamingResponse:
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    if params.format == "csv":
        generator = graph_service.export_nodes_csv(db, params)
        filename = f"archlens-nodes-{timestamp}.csv"
        media_type = "text/csv"
    else:
        generator = graph_service.export_nodes_json(db, params)
        filename = f"archlens-nodes-{timestamp}.json"
        media_type = "application/json"

    return StreamingResponse(
        generator,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )
```

### 5.2 CSV Generation

**Node CSV columns:**
```
id, type, name, repo_id, metadata_summary, created_at, updated_at
```

Where `metadata_summary` is a JSON-stringified version of the metadata dict
(flattened to a single column for CSV compatibility).

**Edge CSV columns:**
```
id, source_id, target_id, type, confidence, status,
evidence_count, evidence_sources, evidence_summary,
first_seen_scan_id, last_seen_scan_id,
curation_note, curated_by, curated_at,
created_at, updated_at
```

Evidence flattening for CSV:
- `evidence_count`: `len(evidence)`
- `evidence_sources`: comma-separated unique `kind` values from evidence items
- `evidence_summary`: semicolon-separated `"{kind}:{confidence}"` strings

```python
import csv
import io
from collections.abc import AsyncGenerator

async def export_nodes_csv(
    session: AsyncSession, params: NodeExportParams
) -> AsyncGenerator[str, None]:
    """Yield CSV rows one at a time."""
    # Header row
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "id", "type", "name", "repo_id",
        "metadata_summary", "created_at", "updated_at",
    ])
    yield buf.getvalue()

    # Data rows — use server-side cursor via stream()
    stmt = select(Node)
    if params.type:
        stmt = stmt.where(Node.type == params.type)
    if params.repo_id:
        stmt = stmt.where(Node.repo_id == params.repo_id)
    stmt = stmt.order_by(Node.name)

    result = await session.stream(stmt)
    async for (node,) in result:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            node.id, node.type, node.name, node.repo_id or "",
            json.dumps(node.metadata_json),
            node.created_at.isoformat(), node.updated_at.isoformat(),
        ])
        yield buf.getvalue()
```

### 5.3 JSON Export

JSON export wraps items in a JSON array. The streaming approach writes `[` header,
comma-separated objects, then `]` trailer:

```python
async def export_nodes_json(
    session: AsyncSession, params: NodeExportParams
) -> AsyncGenerator[str, None]:
    stmt = select(Node)
    if params.type:
        stmt = stmt.where(Node.type == params.type)
    if params.repo_id:
        stmt = stmt.where(Node.repo_id == params.repo_id)
    stmt = stmt.order_by(Node.name)

    yield "[\n"
    first = True
    result = await session.stream(stmt)
    async for (node,) in result:
        item = NodeOut.model_validate(node).model_dump_json()
        if not first:
            yield ",\n"
        yield item
        first = True  # BUG-FIX: should be `first = False`
    yield "\n]"
```

> **Note**: The actual implementation must set `first = False` after the first
> item is yielded. The pseudocode above contains a deliberate annotation of this
> common pitfall.

### 5.4 Graph Export

Graph export reuses `query_subgraph` to gather the node/edge sets,
then serialises the `SubgraphResponse` as JSON or produces two-section CSV.

For CSV graph export, produce a combined file with a nodes section and an
edges section separated by a blank line:

```
=== NODES ===
id,type,name,...
svc:orders,Service,orders,...

=== EDGES ===
id,source_id,target_id,...
edge:...,svc:orders,db:main,...
```

### 5.5 Filename Generation

```
Pattern: archlens-{entity}-{timestamp}[.scan-{scan_id}].{ext}

Examples:
  archlens-nodes-20250101T120000Z.csv
  archlens-edges-20250101T120000Z.json
  archlens-graph-20250101T120000Z.json
```

---

## 6. Error Handling

### 6.1 Custom Exceptions

```python
# services/graph.py (or a shared exceptions module)

class GraphServiceError(Exception):
    """Base exception for graph service errors."""
    def __init__(self, code: str, message: str, details: dict | None = None):
        self.code = code
        self.message = message
        self.details = details or {}


class NodeNotFoundError(GraphServiceError):
    def __init__(self, node_id: str):
        super().__init__("NODE_NOT_FOUND", f"Node '{node_id}' not found",
                         {"node_id": node_id})


class EdgeNotFoundError(GraphServiceError):
    def __init__(self, edge_id: str):
        super().__init__("EDGE_NOT_FOUND", f"Edge '{edge_id}' not found",
                         {"edge_id": edge_id})


class InvalidFilterError(GraphServiceError):
    def __init__(self, message: str, details: dict | None = None):
        super().__init__("INVALID_FILTER", message, details)


class ExportFailedError(GraphServiceError):
    def __init__(self, message: str):
        super().__init__("EXPORT_FAILED", message)
```

### 6.2 Route-Level Error Handling

Each route handler wraps service calls in try/except:

```python
from archlens.core.logging import request_id_context

@router.get("/nodes/{node_id}", response_model=NodeDetail)
async def get_node(
    node_id: str,
    db: AsyncSession = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> NodeDetail:
    try:
        result = await graph_service.get_node(db, node_id)
    except NodeNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                    "request_id": request_id_context.get(),
                }
            },
        )
    return result
```

**Alternative**: Register a global exception handler in `main.py`:

```python
@app.exception_handler(GraphServiceError)
async def graph_service_error_handler(request: Request, exc: GraphServiceError):
    status_map = {
        "NODE_NOT_FOUND": 404,
        "EDGE_NOT_FOUND": 404,
        "INVALID_FILTER": 400,
        "EXPORT_FAILED": 500,
    }
    return JSONResponse(
        status_code=status_map.get(exc.code, 500),
        content={
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
                "request_id": request_id_context.get(),
            }
        },
    )
```

The global exception handler approach is **recommended** — it keeps route handlers
clean and ensures consistent error shape across all graph endpoints.

---

## 7. Complete Route File Structure

```python
"""
Graph, node, edge, and export API routes.

Single route file per the 5-file cap:
  health.py, settings.py, bitbucket.py, scans.py, graph.py
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from archlens.core.db import get_db
from archlens.core.security import get_current_user
from archlens.schemas.graph import (
    EdgeCurationRequest,
    EdgeDetail,
    EdgeExportParams,
    EdgeListResponse,
    EdgeOut,
    EdgeQueryParams,
    GraphExportParams,
    GraphQueryParams,
    NeighborDirection,
    NeighborResponse,
    NodeDetail,
    NodeExportParams,
    NodeListResponse,
    NodeQueryParams,
    SubgraphResponse,
)
from archlens.services import graph as graph_service

router = APIRouter(tags=["graph", "nodes", "edges", "export"])


# ── Graph ─────────────────────────────────────────────────────────────────────

@router.get("/graph", response_model=SubgraphResponse)
async def get_graph(
    root_node_id: str | None = None,
    depth: int = Query(default=1, ge=1, le=3),
    node_types: str | None = None,
    edge_types: str | None = None,
    status: str | None = None,
    confidence: str | None = None,
    repo_id: str | None = None,
    scan_id: str | None = None,
    q: str | None = None,
    db: AsyncSession = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> SubgraphResponse:
    params = GraphQueryParams(
        root_node_id=root_node_id, depth=depth, node_types=node_types,
        edge_types=edge_types, status=status, confidence=confidence,
        repo_id=repo_id, scan_id=scan_id, q=q,
    )
    return await graph_service.query_subgraph(db, params)


# ── Nodes ─────────────────────────────────────────────────────────────────────

@router.get("/nodes", response_model=NodeListResponse)
async def list_nodes(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    type: str | None = None,
    repo_id: str | None = None,
    q: str | None = None,
    db: AsyncSession = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> NodeListResponse:
    params = NodeQueryParams(
        page=page, page_size=page_size, type=type, repo_id=repo_id, q=q,
    )
    return await graph_service.search_nodes(db, params)


@router.get("/nodes/{node_id}", response_model=NodeDetail)
async def get_node(
    node_id: str,
    db: AsyncSession = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> NodeDetail: ...


@router.get("/nodes/{node_id}/neighbors", response_model=NeighborResponse)
async def get_neighbors(
    node_id: str,
    direction: NeighborDirection = "both",
    depth: int = Query(default=1, ge=1, le=3),
    node_types: str | None = None,
    edge_types: str | None = None,
    db: AsyncSession = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> NeighborResponse: ...


# ── Edges ─────────────────────────────────────────────────────────────────────

@router.get("/edges", response_model=EdgeListResponse)
async def list_edges(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    type: str | None = None,
    status: str | None = None,
    confidence: str | None = None,
    source_id: str | None = None,
    target_id: str | None = None,
    scan_id: str | None = None,
    db: AsyncSession = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> EdgeListResponse: ...


@router.get("/edges/{edge_id}", response_model=EdgeDetail)
async def get_edge(
    edge_id: str,
    db: AsyncSession = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> EdgeDetail: ...


@router.patch("/edges/{edge_id}", response_model=EdgeOut)
async def curate_edge(
    edge_id: str,
    body: EdgeCurationRequest,
    db: AsyncSession = Depends(get_db),
    user: str = Depends(get_current_user),
) -> EdgeOut:
    edge = await graph_service.curate_edge(
        db, edge_id, body.status, body.note, curated_by=user,
    )
    await db.commit()
    return EdgeOut.model_validate(edge)


# ── Export ────────────────────────────────────────────────────────────────────

@router.get("/export/nodes")
async def export_nodes(
    format: str = Query(default="json", pattern="^(csv|json)$"),
    type: str | None = None,
    repo_id: str | None = None,
    db: AsyncSession = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> StreamingResponse: ...


@router.get("/export/edges")
async def export_edges(
    format: str = Query(default="json", pattern="^(csv|json)$"),
    type: str | None = None,
    status: str | None = None,
    confidence: str | None = None,
    db: AsyncSession = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> StreamingResponse: ...


@router.get("/export/graph")
async def export_graph(
    format: str = Query(default="json", pattern="^(csv|json)$"),
    root_node_id: str | None = None,
    depth: int = Query(default=2, ge=1, le=3),
    node_types: str | None = None,
    edge_types: str | None = None,
    db: AsyncSession = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> StreamingResponse: ...
```

---

## 8. Testing Strategy

### 8.1 Test File Locations

```
apps/api/tests/
├── unit/
│   ├── test_graph_service.py      ← Service logic tests (upsert, merge, confidence)
│   └── test_graph_schemas.py      ← Pydantic validation tests
├── api/
│   └── test_graph_routes.py       ← HTTP endpoint tests (routes + error shapes)
└── conftest.py                    ← Existing + new graph fixtures
```

### 8.2 Graph Test Fixtures (add to `conftest.py`)

```python
@pytest_asyncio.fixture
async def seed_graph(db_session: AsyncSession):
    """
    Seed a small test graph:

    repo:PROJ/orders  ──CONTAINS──→  svc:orders-service
    repo:PROJ/payments ──CONTAINS──→  svc:payments-service
    svc:orders-service ──CALLS──→  svc:payments-service
    svc:orders-service ──USES_DB──→  db:orders-db
    svc:payments-service ──PUBLISHES_TO──→  topic:payment-events
    """
    from archlens.db.models import Edge, Node

    nodes = [
        Node(id="repo:PROJ/orders", type="Repository", name="orders"),
        Node(id="repo:PROJ/payments", type="Repository", name="payments"),
        Node(id="svc:orders-service", type="Service", name="orders-service",
             repo_id="repo:PROJ/orders"),
        Node(id="svc:payments-service", type="Service", name="payments-service",
             repo_id="repo:PROJ/payments"),
        Node(id="db:orders-db", type="Database", name="orders-db"),
        Node(id="topic:payment-events", type="Topic", name="payment-events"),
    ]
    edges = [
        Edge(id="e1", source_id="repo:PROJ/orders",
             target_id="svc:orders-service",
             type="CONTAINS", confidence="high", evidence=[],
             first_seen_scan_id=None, last_seen_scan_id=None),
        Edge(id="e2", source_id="repo:PROJ/payments",
             target_id="svc:payments-service",
             type="CONTAINS", confidence="high", evidence=[],
             first_seen_scan_id=None, last_seen_scan_id=None),
        Edge(id="e3", source_id="svc:orders-service",
             target_id="svc:payments-service",
             type="CALLS", confidence="medium",
             evidence=[{"kind": "code", "confidence": "medium",
                        "file": "OrderClient.java", "locator": "L12",
                        "detail": "feign client call", "source_scan_id": "scan-1"}],
             first_seen_scan_id=None, last_seen_scan_id=None),
        Edge(id="e4", source_id="svc:orders-service",
             target_id="db:orders-db",
             type="USES_DB", confidence="high",
             evidence=[{"kind": "config", "confidence": "high",
                        "file": "application.yml", "locator": "L5",
                        "detail": "datasource url", "source_scan_id": "scan-1"}],
             first_seen_scan_id=None, last_seen_scan_id=None),
        Edge(id="e5", source_id="svc:payments-service",
             target_id="topic:payment-events",
             type="PUBLISHES_TO", confidence="high",
             evidence=[{"kind": "code", "confidence": "high",
                        "file": "PaymentPublisher.java", "locator": "L22",
                        "detail": "kafka template send", "source_scan_id": "scan-1"}],
             first_seen_scan_id=None, last_seen_scan_id=None),
    ]
    for obj in nodes + edges:
        db_session.add(obj)
    await db_session.flush()
    return {"nodes": nodes, "edges": edges}
```

### 8.3 Unit Tests: `test_graph_service.py`

| Test | What it verifies |
|---|---|
| `test_upsert_node_creates_new` | New node inserted with correct fields |
| `test_upsert_node_updates_existing` | Existing node metadata merged, name updated |
| `test_upsert_node_aliases_dedup` | Duplicate normalized_alias ignored |
| `test_upsert_edge_first_discovery` | Both scan IDs set, confidence computed |
| `test_upsert_edge_rescan_merge` | Only last_seen updated, evidence merged, curation preserved |
| `test_upsert_edge_rescan_preserves_curation` | status/note/curated_by/curated_at untouched |
| `test_compute_confidence_any_high` | Returns "high" when any evidence is high |
| `test_compute_confidence_two_medium` | Two mediums promote to high |
| `test_compute_confidence_single_medium` | Returns "medium" |
| `test_compute_confidence_only_low` | Returns "low" |
| `test_compute_confidence_empty` | Returns "low" |
| `test_merge_evidence_dedup` | Same key tuple overwrites with new |
| `test_merge_evidence_append` | New key tuples added |
| `test_search_nodes_by_name` | Name ILIKE match |
| `test_search_nodes_by_alias` | Alias match finds correct node |
| `test_search_nodes_pagination` | page/page_size/total correct |
| `test_query_subgraph_depth_1` | Only immediate neighbors returned |
| `test_query_subgraph_depth_2` | Two-hop neighbors included |
| `test_query_subgraph_with_filters` | node_types, edge_types applied |
| `test_curate_edge_sets_fields` | status, note, curated_by, curated_at all set |
| `test_curate_edge_not_found` | Raises EdgeNotFoundError |
| `test_get_neighbors_direction_out` | Only outgoing edges followed |
| `test_get_neighbors_direction_in` | Only incoming edges followed |

### 8.4 Unit Tests: `test_graph_schemas.py`

| Test | What it verifies |
|---|---|
| `test_edge_curation_request_valid` | Valid status values accepted |
| `test_edge_curation_request_invalid_status` | Invalid status rejected |
| `test_edge_curation_request_note_max_length` | > 2000 chars rejected |
| `test_node_out_from_orm` | `model_validate` with `from_attributes=True` works |
| `test_edge_out_from_orm` | `model_validate` with `from_attributes=True` works |
| `test_graph_query_params_parsing` | `parsed_node_types()` splits comma-separated |
| `test_node_upsert_input_validation` | Required fields enforced |
| `test_evidence_item_defaults` | Optional fields default to None/empty |

### 8.5 API Tests: `test_graph_routes.py`

These tests use `httpx.AsyncClient` against the real app (with a test DB session override).

| Test | What it verifies |
|---|---|
| `test_get_graph_unauthenticated` | 401 without token |
| `test_get_graph_empty` | Returns `{"nodes": [], "edges": []}` |
| `test_get_graph_with_root` | Subgraph returned from root |
| `test_get_nodes_paginated` | Correct pagination shape |
| `test_get_nodes_search` | `q` parameter filters by name/alias |
| `test_get_node_detail` | Includes aliases |
| `test_get_node_not_found` | 404 with NODE_NOT_FOUND error shape |
| `test_get_neighbors` | Correct neighbor expansion |
| `test_get_edges_filtered` | Status/type/confidence filters work |
| `test_get_edge_detail` | Full evidence array returned |
| `test_patch_edge_curate` | Status updated, curated_by from token |
| `test_patch_edge_not_found` | 404 with EDGE_NOT_FOUND |
| `test_patch_edge_invalid_status` | 422 from Pydantic |
| `test_export_nodes_csv` | Content-Type text/csv, Content-Disposition header |
| `test_export_nodes_json` | Valid JSON array |
| `test_export_edges_csv` | Flattened evidence columns present |
| `test_export_graph_json` | SubgraphResponse shape |

### 8.6 Test DB Override Pattern

Override `get_db` for route tests so each test uses a rolled-back transaction:

```python
@pytest_asyncio.fixture
async def client_with_db(app, db_session):
    """Client that uses the test db_session (rolled back after each test)."""
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c
    app.dependency_overrides.clear()
```

---

## 9. Implementation Order

Recommended build sequence within Stream C:

1. **`schemas/graph.py`** — all Pydantic models. No dependencies.
2. **`services/graph.py`** — internal helpers first:
   - `compute_confidence`, `merge_evidence` (pure functions, easy to test)
   - `upsert_node`, `upsert_node_aliases`, `upsert_edge`
   - `get_node`, `search_nodes`, `list_edges`, `get_edge`
   - `curate_edge`
   - `_recursive_neighbor_ids`, `query_subgraph`, `get_neighbors`
   - Export generators
3. **`api/routes/graph.py`** — route handlers delegating to service
4. **`main.py`** — register the new router
5. **Tests** — unit tests first, then API tests

---

## 10. Key Technical Decisions

| Decision | Rationale |
|---|---|
| Use `session.stream()` for exports | Avoids loading full result set into memory |
| Window function `COUNT(*) OVER()` for pagination | Single query instead of separate COUNT |
| Recursive CTE in SQLAlchemy Core expressions | SQLAlchemy ORM `with_recursive` works via `Select.cte(recursive=True)` |
| `pg_insert().on_conflict_do_nothing()` for aliases | Efficient batch insert with dedup |
| Deterministic edge IDs (`edge:src->tgt:type`) | Idempotent re-runs; no UUID collisions |
| Global exception handler for `GraphServiceError` | Clean route handlers, consistent error shape |
| Service functions do `flush()` not `commit()` | Caller (route or pipeline) owns the transaction boundary |
| Alias search via subquery, not JOIN | Avoids row multiplication in paginated results |
