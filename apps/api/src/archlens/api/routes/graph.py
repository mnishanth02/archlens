"""
Graph API endpoints: nodes, edges, subgraph, and export.

All endpoints require authentication via ``Depends(get_current_user)``.
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from archlens.core.db import get_db
from archlens.core.logging import request_id_context
from archlens.core.security import get_current_user
from archlens.schemas.graph import (
    EdgeCurationRequest,
    EdgeDetail,
    EdgeListResponse,
    EdgeOut,
    EdgeQueryParams,
    GraphQueryParams,
    NeighborResponse,
    NodeDetail,
    NodeListResponse,
    NodeQueryParams,
    SubgraphResponse,
)
from archlens.services import graph as graph_service
from archlens.services.graph import (
    EdgeNotFoundError,
    GraphServiceError,
    NodeNotFoundError,
)

router = APIRouter()


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------

_STATUS_MAP: dict[str, int] = {
    "NODE_NOT_FOUND": 404,
    "EDGE_NOT_FOUND": 404,
    "INVALID_FILTER": 400,
    "EXPORT_FAILED": 500,
}


def _error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": details or {},
                "request_id": request_id_context.get(),
            }
        },
    )


def _graph_error_response(exc: GraphServiceError) -> JSONResponse:
    return _error_response(
        status_code=_STATUS_MAP.get(exc.code, 500),
        code=exc.code,
        message=exc.message,
        details=exc.details,
    )


def _ts() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


# ---------------------------------------------------------------------------
# Node endpoints
# ---------------------------------------------------------------------------


@router.get(
    "/nodes",
    response_model=NodeListResponse,
    tags=["nodes"],
    operation_id="nodes-list",
)
async def list_nodes(
    q: str | None = None,
    type: str | None = None,
    repo_id: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),  # noqa: B008
    _user: str = Depends(get_current_user),  # noqa: B008
) -> NodeListResponse:
    params = NodeQueryParams(
        q=q, type=type, repo_id=repo_id, page=page, page_size=page_size
    )
    return await graph_service.search_nodes(db, params)


@router.get(
    "/nodes/{node_id}",
    response_model=NodeDetail,
    tags=["nodes"],
    operation_id="nodes-get",
)
async def get_node(
    node_id: Annotated[str, Path(description="Node identifier (may contain colons)")],
    db: AsyncSession = Depends(get_db),  # noqa: B008
    _user: str = Depends(get_current_user),  # noqa: B008
) -> NodeDetail | JSONResponse:
    try:
        detail = await graph_service.get_node(db, node_id)
    except GraphServiceError as exc:
        return _graph_error_response(exc)
    if detail is None:
        return _error_response(
            status_code=404,
            code="NODE_NOT_FOUND",
            message=f"Node '{node_id}' not found",
        )
    return detail


@router.get(
    "/nodes/{node_id}/neighbors",
    response_model=NeighborResponse,
    tags=["nodes"],
    operation_id="nodes-neighbors",
)
async def get_neighbors(
    node_id: Annotated[str, Path(description="Node identifier")],
    direction: str = Query(default="both", pattern="^(in|out|both)$"),
    depth: int = Query(default=1, ge=1, le=3),
    edge_types: str | None = Query(default=None, description="Comma-separated"),
    db: AsyncSession = Depends(get_db),  # noqa: B008
    _user: str = Depends(get_current_user),  # noqa: B008
) -> NeighborResponse | JSONResponse:
    parsed_edge_types = (
        [t.strip() for t in edge_types.split(",") if t.strip()]
        if edge_types
        else None
    )
    try:
        return await graph_service.get_neighbors(
            db, node_id, direction=direction, depth=depth,
            edge_types=parsed_edge_types,
        )
    except NodeNotFoundError as exc:
        return _graph_error_response(exc)


# ---------------------------------------------------------------------------
# Edge endpoints
# ---------------------------------------------------------------------------


@router.get(
    "/edges",
    response_model=EdgeListResponse,
    tags=["edges"],
    operation_id="edges-list",
)
async def list_edges(
    source_id: str | None = None,
    target_id: str | None = None,
    type: str | None = None,
    status: str | None = None,
    confidence: str | None = None,
    scan_id: str | None = None,
    include_evidence: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),  # noqa: B008
    _user: str = Depends(get_current_user),  # noqa: B008
) -> EdgeListResponse:
    params = EdgeQueryParams(
        source_id=source_id,
        target_id=target_id,
        type=type,
        status=status,
        confidence=confidence,
        scan_id=scan_id,
        include_evidence=include_evidence,
        page=page,
        page_size=page_size,
    )
    return await graph_service.list_edges(db, params)


@router.get(
    "/edges/{edge_id}",
    response_model=EdgeDetail,
    tags=["edges"],
    operation_id="edges-get",
)
async def get_edge(
    edge_id: Annotated[str, Path(description="Edge identifier")],
    db: AsyncSession = Depends(get_db),  # noqa: B008
    _user: str = Depends(get_current_user),  # noqa: B008
) -> EdgeDetail | JSONResponse:
    try:
        detail = await graph_service.get_edge(db, edge_id)
    except GraphServiceError as exc:
        return _graph_error_response(exc)
    if detail is None:
        return _error_response(
            status_code=404,
            code="EDGE_NOT_FOUND",
            message=f"Edge '{edge_id}' not found",
        )
    return detail


@router.patch(
    "/edges/{edge_id}",
    response_model=EdgeOut,
    tags=["edges"],
    operation_id="edges-curate",
)
async def curate_edge(
    edge_id: Annotated[str, Path(description="Edge identifier")],
    body: EdgeCurationRequest,
    db: AsyncSession = Depends(get_db),  # noqa: B008
    user: str = Depends(get_current_user),  # noqa: B008
) -> EdgeOut | JSONResponse:
    try:
        edge = await graph_service.curate_edge(
            db, edge_id, body.status, body.note, curated_by=user,
        )
        await db.commit()
        return EdgeOut.model_validate(edge)
    except EdgeNotFoundError as exc:
        return _graph_error_response(exc)


# ---------------------------------------------------------------------------
# Subgraph endpoint
# ---------------------------------------------------------------------------


@router.get(
    "/graph",
    response_model=SubgraphResponse,
    tags=["graph"],
    operation_id="graph-subgraph",
)
async def get_subgraph(
    root_node_id: str | None = None,
    depth: int = Query(default=1, ge=1, le=3),
    node_types: str | None = None,
    edge_types: str | None = None,
    status: str | None = None,
    confidence: str | None = None,
    repo_id: str | None = None,
    scan_id: str | None = None,
    q: str | None = None,
    include_evidence: bool = Query(default=False),
    max_nodes: int = Query(default=250, ge=1, le=500),
    db: AsyncSession = Depends(get_db),  # noqa: B008
    _user: str = Depends(get_current_user),  # noqa: B008
) -> SubgraphResponse:
    params = GraphQueryParams(
        root_node_id=root_node_id,
        depth=depth,
        node_types=node_types,
        edge_types=edge_types,
        status=status,
        confidence=confidence,
        repo_id=repo_id,
        scan_id=scan_id,
        q=q,
        include_evidence=include_evidence,
        max_nodes=max_nodes,
    )
    return await graph_service.query_subgraph(db, params)


# ---------------------------------------------------------------------------
# Export endpoints
# ---------------------------------------------------------------------------


@router.get(
    "/export/nodes",
    tags=["export"],
    operation_id="export-nodes",
    responses={
        200: {
            "description": "Export file",
            "content": {
                "application/json": {"schema": {"type": "string", "format": "binary"}},
                "text/csv": {"schema": {"type": "string", "format": "binary"}},
            },
            "headers": {
                "Content-Disposition": {
                    "description": "Attachment filename",
                    "schema": {"type": "string"},
                }
            },
        }
    },
)
async def export_nodes(
    format: str = Query(default="json", pattern="^(csv|json)$"),
    type: str | None = None,
    repo_id: str | None = None,
    db: AsyncSession = Depends(get_db),  # noqa: B008
    _user: str = Depends(get_current_user),  # noqa: B008
) -> StreamingResponse:
    params = NodeQueryParams(type=type, repo_id=repo_id)
    if format == "csv":
        gen = graph_service.export_nodes_csv(db, params)
        media = "text/csv"
    else:
        gen = graph_service.export_nodes_json(db, params)
        media = "application/json"
    filename = f"archlens-nodes-{_ts()}.{format}"
    return StreamingResponse(
        gen,
        media_type=media,
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get(
    "/export/edges",
    tags=["export"],
    operation_id="export-edges",
    responses={
        200: {
            "description": "Export file",
            "content": {
                "application/json": {"schema": {"type": "string", "format": "binary"}},
                "text/csv": {"schema": {"type": "string", "format": "binary"}},
            },
            "headers": {
                "Content-Disposition": {
                    "description": "Attachment filename",
                    "schema": {"type": "string"},
                }
            },
        }
    },
)
async def export_edges(
    format: str = Query(default="json", pattern="^(csv|json)$"),
    type: str | None = None,
    status: str | None = None,
    confidence: str | None = None,
    db: AsyncSession = Depends(get_db),  # noqa: B008
    _user: str = Depends(get_current_user),  # noqa: B008
) -> StreamingResponse:
    params = EdgeQueryParams(type=type, status=status, confidence=confidence)
    if format == "csv":
        gen = graph_service.export_edges_csv(db, params)
        media = "text/csv"
    else:
        gen = graph_service.export_edges_json(db, params)
        media = "application/json"
    filename = f"archlens-edges-{_ts()}.{format}"
    return StreamingResponse(
        gen,
        media_type=media,
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get(
    "/export/graph",
    tags=["export"],
    operation_id="export-graph",
    responses={
        200: {
            "description": "Export file",
            "content": {
                "application/json": {"schema": {"type": "string", "format": "binary"}},
                "text/csv": {"schema": {"type": "string", "format": "binary"}},
            },
            "headers": {
                "Content-Disposition": {
                    "description": "Attachment filename",
                    "schema": {"type": "string"},
                }
            },
        }
    },
)
async def export_graph(
    format: str = Query(default="json", pattern="^(csv|json)$"),
    root_node_id: str | None = None,
    depth: int = Query(default=2, ge=1, le=3),
    node_types: str | None = None,
    edge_types: str | None = None,
    max_nodes: int = Query(
        default=10000,
        ge=1,
        le=50000,
        description="Maximum nodes in export",
    ),
    db: AsyncSession = Depends(get_db),  # noqa: B008
    _user: str = Depends(get_current_user),  # noqa: B008
) -> StreamingResponse:
    params = GraphQueryParams.model_construct(
        root_node_id=root_node_id,
        depth=depth,
        node_types=node_types,
        edge_types=edge_types,
        max_nodes=max_nodes,
    )
    gen = graph_service.export_graph(db, params, format=format)
    media = "text/csv" if format == "csv" else "application/json"
    filename = f"archlens-graph-{_ts()}.{format}"
    return StreamingResponse(
        gen,
        media_type=media,
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
