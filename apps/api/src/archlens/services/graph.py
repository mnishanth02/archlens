"""
Graph persistence and query service.

All functions are async, accept an AsyncSession, and flush() but do NOT commit.
The caller (route handler) owns the transaction boundary.
"""
from __future__ import annotations

import csv
import io
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, func, literal_column, or_, select, union_all
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from archlens.core.logging import get_logger
from archlens.db.models import Edge, Node, NodeAlias
from archlens.schemas.graph import (
    AliasInput,
    EdgeDetail,
    EdgeListResponse,
    EdgeOut,
    EdgeQueryParams,
    EdgeUpsertInput,
    EvidenceItem,
    GraphQueryParams,
    NeighborResponse,
    NodeDetail,
    NodeListResponse,
    NodeOut,
    NodeQueryParams,
    NodeUpsertInput,
    SubgraphResponse,
)

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Custom exceptions
# ---------------------------------------------------------------------------


class GraphServiceError(Exception):
    def __init__(
        self, code: str, message: str, details: dict[str, Any] | None = None
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


class NodeNotFoundError(GraphServiceError):
    def __init__(self, node_id: str) -> None:
        super().__init__(
            "NODE_NOT_FOUND",
            f"Node '{node_id}' not found",
            {"node_id": node_id},
        )


class EdgeNotFoundError(GraphServiceError):
    def __init__(self, edge_id: str) -> None:
        super().__init__(
            "EDGE_NOT_FOUND",
            f"Edge '{edge_id}' not found",
            {"edge_id": edge_id},
        )


class InvalidFilterError(GraphServiceError):
    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__("INVALID_FILTER", message, details)


class ExportFailedError(GraphServiceError):
    def __init__(self, message: str) -> None:
        super().__init__("EXPORT_FAILED", message)


# ---------------------------------------------------------------------------
# Confidence & evidence helpers
# ---------------------------------------------------------------------------


def _aggregate_confidence(levels: list[str]) -> str:
    if "high" in levels:
        return "high"
    medium_count = levels.count("medium")
    if medium_count >= 2:
        return "high"
    if medium_count == 1:
        return "medium"
    return "low"


def compute_confidence(evidence: list[EvidenceItem]) -> str:
    if not evidence:
        return "low"
    return _aggregate_confidence([e.confidence for e in evidence])


def compute_confidence_from_dicts(evidence: list[dict[str, Any]]) -> str:
    if not evidence:
        return "low"
    return _aggregate_confidence([e.get("confidence", "low") for e in evidence])


def merge_evidence(
    existing: list[dict[str, Any]], new: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Merge evidence lists, deduplicating by (kind, file, locator). New wins."""

    def _key(e: dict[str, Any]) -> tuple[Any, ...]:
        return (e.get("kind"), e.get("file"), e.get("locator"))

    merged: dict[tuple[Any, ...], dict[str, Any]] = {}
    for e in existing:
        merged[_key(e)] = e
    for e in new:
        merged[_key(e)] = e  # overwrite on collision
    return list(merged.values())


def _escape_like(term: str) -> str:
    """Escape SQL LIKE wildcard characters."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# ---------------------------------------------------------------------------
# Node upsert
# ---------------------------------------------------------------------------


async def upsert_node(session: AsyncSession, data: NodeUpsertInput) -> Node:
    """Insert or update a node. Merges metadata (new wins). Upserts aliases."""
    node = await session.get(Node, data.id)
    if node is not None:
        node.name = data.name
        node.type = data.type
        node.repo_id = data.repo_id
        node.metadata_json = {**node.metadata_json, **data.metadata}
    else:
        node = Node(
            id=data.id,
            type=data.type,
            name=data.name,
            repo_id=data.repo_id,
            metadata_json=data.metadata,
        )
        session.add(node)

    await session.flush()

    if data.aliases:
        await upsert_node_aliases(session, data.id, data.aliases)

    return node


async def upsert_node_aliases(
    session: AsyncSession,
    node_id: str,
    aliases: list[AliasInput],
) -> list[NodeAlias]:
    """Batch-upsert aliases. ON CONFLICT (node_id, normalized_alias) update source."""
    if not aliases:
        return []

    for alias_input in aliases:
        stmt = pg_insert(NodeAlias).values(
            node_id=node_id,
            alias=alias_input.alias,
            normalized_alias=alias_input.normalized_alias,
            source=alias_input.source,
        )
        stmt = stmt.on_conflict_do_update(
            constraint="uq_node_aliases_node_id_normalized_alias",
            set_={"source": stmt.excluded.source},
        )
        await session.execute(stmt)

    await session.flush()

    result = await session.execute(
        select(NodeAlias).where(NodeAlias.node_id == node_id)
    )
    return list(result.scalars().all())


# ---------------------------------------------------------------------------
# Edge upsert
# ---------------------------------------------------------------------------


async def upsert_edge(session: AsyncSession, data: EdgeUpsertInput) -> Edge:
    """Insert or update an edge. Preserves curation on rescan."""
    edge_id = f"edge:{data.source_id}->{data.target_id}:{data.type}"
    new_evidence_dicts = [e.model_dump() for e in data.evidence]

    edge = await session.get(Edge, edge_id)
    if edge is not None:
        # Rescan: merge evidence, recompute confidence, preserve curation
        merged = merge_evidence(edge.evidence, new_evidence_dicts)
        edge.evidence = merged
        edge.confidence = compute_confidence_from_dicts(merged)
        edge.last_seen_scan_id = data.scan_id
        edge.metadata_json = {**edge.metadata_json, **data.metadata}
    else:
        confidence = compute_confidence(data.evidence)
        edge = Edge(
            id=edge_id,
            source_id=data.source_id,
            target_id=data.target_id,
            type=data.type,
            confidence=confidence,
            evidence=new_evidence_dicts,
            status="discovered",
            first_seen_scan_id=data.scan_id,
            last_seen_scan_id=data.scan_id,
            metadata_json=data.metadata,
        )
        session.add(edge)

    await session.flush()
    return edge


# ---------------------------------------------------------------------------
# Node queries
# ---------------------------------------------------------------------------


async def search_nodes(
    session: AsyncSession, params: NodeQueryParams
) -> NodeListResponse:
    """Paginated node search with optional type/repo_id/text filters."""
    stmt: Select[tuple[Node, int]] = select(
        Node, func.count().over().label("total")
    )

    if params.type is not None:
        stmt = stmt.where(Node.type == params.type)
    if params.repo_id is not None:
        stmt = stmt.where(Node.repo_id == params.repo_id)
    if params.q:
        escaped = _escape_like(params.q)
        pattern = f"%{escaped}%"
        alias_subq = (
            select(NodeAlias.node_id)
            .where(func.lower(NodeAlias.normalized_alias).like(func.lower(pattern)))
            .correlate(None)
            .scalar_subquery()
        )
        stmt = stmt.where(
            or_(
                func.lower(Node.name).like(func.lower(pattern)),
                Node.id.in_(alias_subq),
            )
        )

    stmt = stmt.order_by(Node.name)
    offset = (params.page - 1) * params.page_size
    stmt = stmt.offset(offset).limit(params.page_size)

    result = await session.execute(stmt)
    rows = result.all()

    total = rows[0][1] if rows else 0
    items = [NodeOut.model_validate(row[0]) for row in rows]

    return NodeListResponse(
        items=items, page=params.page, page_size=params.page_size, total=total
    )


async def get_node(session: AsyncSession, node_id: str) -> NodeDetail | None:
    """Fetch single node with eagerly-loaded aliases."""
    stmt = (
        select(Node)
        .options(selectinload(Node.aliases))
        .where(Node.id == node_id)
    )
    result = await session.execute(stmt)
    node = result.scalar_one_or_none()
    if node is None:
        return None
    return NodeDetail.model_validate(node)


# ---------------------------------------------------------------------------
# Neighbor expansion (recursive CTE)
# ---------------------------------------------------------------------------


async def _recursive_neighbor_ids(
    session: AsyncSession,
    root_id: str,
    direction: str,
    max_depth: int,
    edge_types: list[str] | None = None,
) -> tuple[set[str], list[str]]:
    """Return (node_ids, edge_ids) reachable from root_id up to max_depth."""
    # Base cases depending on direction
    out_base = (
        select(
            Edge.target_id.label("node_id"),
            Edge.id.label("edge_id"),
            literal_column("1").label("depth"),
        )
        .where(Edge.source_id == root_id)
    )
    in_base = (
        select(
            Edge.source_id.label("node_id"),
            Edge.id.label("edge_id"),
            literal_column("1").label("depth"),
        )
        .where(Edge.target_id == root_id)
    )

    if edge_types:
        out_base = out_base.where(Edge.type.in_(edge_types))
        in_base = in_base.where(Edge.type.in_(edge_types))

    if direction == "out":
        base = out_base
    elif direction == "in":
        base = in_base
    else:  # both
        base = union_all(out_base, in_base)

    cte = base.cte(name="neighbors", recursive=True)

    # Recursive step
    out_rec = (
        select(
            Edge.target_id.label("node_id"),
            Edge.id.label("edge_id"),
            (cte.c.depth + 1).label("depth"),
        )
        .join(cte, Edge.source_id == cte.c.node_id)
        .where(cte.c.depth < max_depth)
    )
    in_rec = (
        select(
            Edge.source_id.label("node_id"),
            Edge.id.label("edge_id"),
            (cte.c.depth + 1).label("depth"),
        )
        .join(cte, Edge.target_id == cte.c.node_id)
        .where(cte.c.depth < max_depth)
    )

    if edge_types:
        out_rec = out_rec.where(Edge.type.in_(edge_types))
        in_rec = in_rec.where(Edge.type.in_(edge_types))

    if direction == "out":
        recursive_part = out_rec
    elif direction == "in":
        recursive_part = in_rec
    else:
        recursive_part = union_all(out_rec, in_rec)

    cte = cte.union_all(recursive_part)

    result = await session.execute(
        select(cte.c.node_id, cte.c.edge_id).select_from(cte)
    )
    rows = result.all()

    node_ids = {row[0] for row in rows}
    edge_ids = list({row[1] for row in rows})
    return node_ids, edge_ids


async def get_neighbors(
    session: AsyncSession,
    node_id: str,
    direction: str = "both",
    depth: int = 1,
    edge_types: list[str] | None = None,
) -> NeighborResponse:
    """Expand neighbors from a node using recursive CTE."""
    center_node = await get_node(session, node_id)
    if center_node is None:
        raise NodeNotFoundError(node_id)

    neighbor_ids, edge_ids = await _recursive_neighbor_ids(
        session, node_id, direction, depth, edge_types
    )

    nodes: list[NodeOut] = []
    if neighbor_ids:
        result = await session.execute(
            select(Node).where(Node.id.in_(neighbor_ids))
        )
        nodes = [NodeOut.model_validate(n) for n in result.scalars().all()]

    edges: list[EdgeOut] = []
    if edge_ids:
        result = await session.execute(
            select(Edge).where(Edge.id.in_(edge_ids))
        )
        edges = [EdgeOut.model_validate(e) for e in result.scalars().all()]

    return NeighborResponse(root=node_id, nodes=nodes, edges=edges)


# ---------------------------------------------------------------------------
# Subgraph query
# ---------------------------------------------------------------------------


async def query_subgraph(
    session: AsyncSession, params: GraphQueryParams
) -> SubgraphResponse:
    """Query a subgraph, optionally rooted at a specific node."""
    node_types = params.parsed_node_types()
    edge_types = params.parsed_edge_types()

    if params.root_node_id:
        # Use CTE to find reachable nodes
        reachable_ids, _ = await _recursive_neighbor_ids(
            session, params.root_node_id, "both", params.depth, edge_types
        )
        reachable_ids.add(params.root_node_id)

        node_stmt = select(Node).where(Node.id.in_(reachable_ids))
    else:
        node_stmt = select(Node)

    # Apply node filters
    if node_types:
        node_stmt = node_stmt.where(Node.type.in_(node_types))
    if params.repo_id:
        node_stmt = node_stmt.where(Node.repo_id == params.repo_id)
    if params.q:
        escaped = _escape_like(params.q)
        pattern = f"%{escaped}%"
        node_stmt = node_stmt.where(func.lower(Node.name).like(func.lower(pattern)))

    node_stmt = node_stmt.order_by(Node.name)

    result = await session.execute(node_stmt)
    all_nodes_rows = result.scalars().all()
    all_node_ids = [n.id for n in all_nodes_rows]

    total_matched = len(all_node_ids)
    truncated = total_matched > params.max_nodes
    node_ids_capped = all_node_ids[: params.max_nodes]
    visible_nodes = [n for n in all_nodes_rows if n.id in set(node_ids_capped)]
    visible_ids = {n.id for n in visible_nodes}
    nodes = [NodeOut.model_validate(n) for n in visible_nodes]

    # Load edges connecting visible nodes
    if visible_ids:
        edge_stmt = select(Edge).where(
            Edge.source_id.in_(visible_ids),
            Edge.target_id.in_(visible_ids),
        )
        if edge_types:
            edge_stmt = edge_stmt.where(Edge.type.in_(edge_types))
        if params.status:
            edge_stmt = edge_stmt.where(Edge.status == params.status)
        if params.confidence:
            edge_stmt = edge_stmt.where(Edge.confidence == params.confidence)
        if params.scan_id:
            edge_stmt = edge_stmt.where(
                or_(
                    Edge.first_seen_scan_id == params.scan_id,
                    Edge.last_seen_scan_id == params.scan_id,
                )
            )
        result = await session.execute(edge_stmt)
        edges = [
            EdgeOut.from_orm_truncated(e, include_evidence=params.include_evidence)
            for e in result.scalars().all()
        ]
    else:
        edges = []

    return SubgraphResponse(
        nodes=nodes, edges=edges, truncated=truncated, total_nodes_matched=total_matched
    )


# ---------------------------------------------------------------------------
# Edge queries
# ---------------------------------------------------------------------------


async def get_edge(session: AsyncSession, edge_id: str) -> EdgeDetail | None:
    """Fetch single edge with source/target names."""
    stmt = (
        select(
            Edge,
            Node.name.label("source_name"),
        )
        .join(Node, Edge.source_id == Node.id)
        .where(Edge.id == edge_id)
    )
    result = await session.execute(stmt)
    row = result.one_or_none()
    if row is None:
        return None

    edge_obj = row[0]
    source_name = row[1]

    # Fetch target name separately
    target_result = await session.execute(
        select(Node.name).where(Node.id == edge_obj.target_id)
    )
    target_name = target_result.scalar_one_or_none()

    detail = EdgeDetail.model_validate(edge_obj)
    detail.source_name = source_name
    detail.target_name = target_name
    return detail


async def list_edges(
    session: AsyncSession, params: EdgeQueryParams
) -> EdgeListResponse:
    """Paginated edge listing with optional filters."""
    stmt: Select[tuple[Edge, int]] = select(
        Edge, func.count().over().label("total")
    )

    if params.type is not None:
        stmt = stmt.where(Edge.type == params.type)
    if params.status is not None:
        stmt = stmt.where(Edge.status == params.status)
    if params.confidence is not None:
        stmt = stmt.where(Edge.confidence == params.confidence)
    if params.source_id is not None:
        stmt = stmt.where(Edge.source_id == params.source_id)
    if params.target_id is not None:
        stmt = stmt.where(Edge.target_id == params.target_id)
    if params.scan_id is not None:
        stmt = stmt.where(
            or_(
                Edge.first_seen_scan_id == params.scan_id,
                Edge.last_seen_scan_id == params.scan_id,
            )
        )

    stmt = stmt.order_by(Edge.created_at.desc())
    offset = (params.page - 1) * params.page_size
    stmt = stmt.offset(offset).limit(params.page_size)

    result = await session.execute(stmt)
    rows = result.all()

    total = rows[0][1] if rows else 0
    items = [
        EdgeOut.from_orm_truncated(row[0], include_evidence=params.include_evidence)
        for row in rows
    ]

    return EdgeListResponse(
        items=items, page=params.page, page_size=params.page_size, total=total
    )


# ---------------------------------------------------------------------------
# Curation
# ---------------------------------------------------------------------------


async def curate_edge(
    session: AsyncSession,
    edge_id: str,
    status: str,
    note: str | None,
    curated_by: str,
) -> Edge:
    """Update edge curation fields. Raises EdgeNotFoundError if not found."""
    edge = await session.get(Edge, edge_id)
    if edge is None:
        raise EdgeNotFoundError(edge_id)

    edge.status = status
    edge.curation_note = note
    edge.curated_by = curated_by
    edge.curated_at = datetime.now(UTC)

    await session.flush()
    return edge


# ---------------------------------------------------------------------------
# Export helpers
# ---------------------------------------------------------------------------


def _node_csv_row(node: Node | NodeOut) -> dict[str, str]:
    metadata = getattr(node, "metadata_json", None)
    if metadata is None:
        metadata = getattr(node, "metadata", {})

    return {
        "id": node.id,
        "type": node.type,
        "name": node.name,
        "repo_id": node.repo_id or "",
        "metadata_summary": json.dumps(metadata, default=str),
        "created_at": node.created_at.isoformat(),
        "updated_at": node.updated_at.isoformat(),
    }


_NODE_CSV_COLUMNS = [
    "id", "type", "name", "repo_id", "metadata_summary",
    "created_at", "updated_at",
]


def _edge_csv_row(edge: Edge | EdgeOut) -> dict[str, str]:
    evidence = edge.evidence or []
    return {
        "id": edge.id,
        "source_id": edge.source_id,
        "target_id": edge.target_id,
        "type": edge.type,
        "confidence": edge.confidence,
        "status": edge.status,
        "evidence_count": str(len(evidence)),
        "evidence_sources": ",".join(
            sorted({e.get("kind", "") for e in evidence})
        ),
        "evidence_summary": ";".join(
            f"{e.get('kind')}:{e.get('confidence')}" for e in evidence
        ),
        "first_seen_scan_id": edge.first_seen_scan_id or "",
        "last_seen_scan_id": edge.last_seen_scan_id or "",
        "curation_note": edge.curation_note or "",
        "curated_by": edge.curated_by or "",
        "curated_at": edge.curated_at.isoformat() if edge.curated_at else "",
        "created_at": edge.created_at.isoformat(),
        "updated_at": edge.updated_at.isoformat(),
    }


_EDGE_CSV_COLUMNS = [
    "id", "source_id", "target_id", "type", "confidence", "status",
    "evidence_count", "evidence_sources", "evidence_summary",
    "first_seen_scan_id", "last_seen_scan_id",
    "curation_note", "curated_by", "curated_at",
    "created_at", "updated_at",
]


async def export_nodes_csv(
    session: AsyncSession, params: NodeQueryParams | None = None
) -> AsyncIterator[str]:
    """Stream nodes as CSV rows."""
    stmt = select(Node).order_by(Node.name)
    if params:
        if params.type:
            stmt = stmt.where(Node.type == params.type)
        if params.repo_id:
            stmt = stmt.where(Node.repo_id == params.repo_id)

    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=_NODE_CSV_COLUMNS)
    writer.writeheader()
    yield buf.getvalue()
    buf.seek(0)
    buf.truncate()

    result = await session.stream(stmt)
    async for row in result.scalars():
        writer.writerow(_node_csv_row(row))
        yield buf.getvalue()
        buf.seek(0)
        buf.truncate()


async def export_edges_csv(
    session: AsyncSession, params: EdgeQueryParams | None = None
) -> AsyncIterator[str]:
    """Stream edges as CSV rows."""
    stmt = select(Edge).order_by(Edge.created_at.desc())
    if params:
        if params.type:
            stmt = stmt.where(Edge.type == params.type)
        if params.status:
            stmt = stmt.where(Edge.status == params.status)
        if params.confidence:
            stmt = stmt.where(Edge.confidence == params.confidence)

    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=_EDGE_CSV_COLUMNS)
    writer.writeheader()
    yield buf.getvalue()
    buf.seek(0)
    buf.truncate()

    result = await session.stream(stmt)
    async for row in result.scalars():
        writer.writerow(_edge_csv_row(row))
        yield buf.getvalue()
        buf.seek(0)
        buf.truncate()


async def export_nodes_json(
    session: AsyncSession, params: NodeQueryParams | None = None
) -> AsyncIterator[str]:
    """Stream nodes as a JSON array."""
    stmt = select(Node).order_by(Node.name)
    if params:
        if params.type:
            stmt = stmt.where(Node.type == params.type)
        if params.repo_id:
            stmt = stmt.where(Node.repo_id == params.repo_id)

    yield "[\n"
    first = True
    result = await session.stream(stmt)
    async for row in result.scalars():
        if not first:
            yield ",\n"
        yield NodeOut.model_validate(row).model_dump_json()
        first = False
    yield "\n]"


async def export_edges_json(
    session: AsyncSession, params: EdgeQueryParams | None = None
) -> AsyncIterator[str]:
    """Stream edges as a JSON array."""
    stmt = select(Edge).order_by(Edge.created_at.desc())
    if params:
        if params.type:
            stmt = stmt.where(Edge.type == params.type)
        if params.status:
            stmt = stmt.where(Edge.status == params.status)
        if params.confidence:
            stmt = stmt.where(Edge.confidence == params.confidence)

    yield "[\n"
    first = True
    result = await session.stream(stmt)
    async for row in result.scalars():
        if not first:
            yield ",\n"
        yield EdgeOut.model_validate(row).model_dump_json()
        first = False
    yield "\n]"


async def export_graph(
    session: AsyncSession,
    params: GraphQueryParams,
    format: str = "json",
) -> AsyncIterator[str]:
    """Export a subgraph as JSON or sectioned CSV."""
    sub = await query_subgraph(session, params)
    if format == "csv":
        yield "# Nodes\n"

        node_buf = io.StringIO()
        node_writer = csv.DictWriter(node_buf, fieldnames=_NODE_CSV_COLUMNS)
        node_writer.writeheader()
        yield node_buf.getvalue()
        node_buf.seek(0)
        node_buf.truncate()

        for node in sub.nodes:
            node_writer.writerow(_node_csv_row(node))
            yield node_buf.getvalue()
            node_buf.seek(0)
            node_buf.truncate()

        yield "\n# Edges\n"

        edge_buf = io.StringIO()
        edge_writer = csv.DictWriter(edge_buf, fieldnames=_EDGE_CSV_COLUMNS)
        edge_writer.writeheader()
        yield edge_buf.getvalue()
        edge_buf.seek(0)
        edge_buf.truncate()

        for edge in sub.edges:
            edge_writer.writerow(_edge_csv_row(edge))
            yield edge_buf.getvalue()
            edge_buf.seek(0)
            edge_buf.truncate()
        return

    yield "{\n"
    yield '"nodes": [\n'
    for i, node in enumerate(sub.nodes):
        if i > 0:
            yield ",\n"
        yield node.model_dump_json()
    yield "\n],\n"
    yield '"edges": [\n'
    for i, edge in enumerate(sub.edges):
        if i > 0:
            yield ",\n"
        yield edge.model_dump_json()
    yield "\n]\n}"
