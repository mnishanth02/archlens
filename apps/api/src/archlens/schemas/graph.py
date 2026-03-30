"""
Graph Pydantic v2 models for nodes, edges, evidence, and query parameters.

Canonical enum values from development-plan.md / phase-1-errata.md:
- EdgeType: CONTAINS, CALLS, USES_DB, PUBLISHES_TO, CONSUMES_FROM, USES_CLOUD_RESOURCE
- EdgeStatus: discovered, confirmed, rejected
- NodeAlias.source: canonical, config, repo, module, match-rule, manual
- Evidence shape: kind, file, locator, detail, source_scan_id, confidence
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

# ---------------------------------------------------------------------------
# Shared type aliases
# ---------------------------------------------------------------------------
NodeType = Literal[
    "Repository",
    "Service",
    "Database",
    "Topic",
    "ExternalSystem",
    "CloudResource",
]
EdgeType = Literal[
    "CONTAINS",
    "CALLS",
    "USES_DB",
    "PUBLISHES_TO",
    "CONSUMES_FROM",
    "USES_CLOUD_RESOURCE",
]
EdgeStatus = Literal["discovered", "confirmed", "rejected"]
Confidence = Literal["high", "medium", "low"]
ExportFormat = Literal["csv", "json"]
NeighborDirection = Literal["in", "out", "both"]

# ---------------------------------------------------------------------------
# Evidence
# ---------------------------------------------------------------------------


class EvidenceItem(BaseModel):
    kind: Literal["config", "code", "filename", "manual"]
    file: str | None = None
    locator: str | None = None
    detail: str
    source_scan_id: str | None = None
    confidence: Confidence


# ---------------------------------------------------------------------------
# Error envelope
# ---------------------------------------------------------------------------


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)
    request_id: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


# ---------------------------------------------------------------------------
# Node schemas (output)
# ---------------------------------------------------------------------------


class NodeAliasOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    alias: str
    normalized_alias: str
    source: str
    created_at: datetime


class NodeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: str
    type: str
    name: str
    repo_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict, alias="metadata_json")
    created_at: datetime
    updated_at: datetime


class NodeDetail(NodeOut):
    aliases: list[NodeAliasOut] = Field(default_factory=list)


class NodeListResponse(BaseModel):
    items: list[NodeOut]
    page: int
    page_size: int
    total: int


# ---------------------------------------------------------------------------
# Edge schemas (output)
# ---------------------------------------------------------------------------


class EdgeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: str
    source_id: str
    target_id: str
    type: str
    confidence: str
    evidence: list[dict[str, Any]] | None = Field(default_factory=list)
    evidence_count: int = 0
    evidence_preview: list[dict[str, Any]] = Field(default_factory=list)
    status: str
    first_seen_scan_id: str | None = None
    last_seen_scan_id: str | None = None
    curation_note: str | None = None
    curated_by: str | None = None
    curated_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict, alias="metadata_json")
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_orm_truncated(
        cls,
        edge: Any,
        include_evidence: bool = False,
        preview_limit: int = 2,
    ) -> EdgeOut:
        """Create EdgeOut with optional evidence truncation.
        Uses model_validate first for correct alias handling (errata E22)."""
        full = cls.model_validate(edge)
        evidence_list = full.evidence or []
        full.evidence_count = len(evidence_list)
        full.evidence_preview = evidence_list[:preview_limit]
        if not include_evidence:
            full.evidence = None
        return full


class EdgeDetail(EdgeOut):
    source_name: str | None = None
    target_name: str | None = None


class EdgeListResponse(BaseModel):
    items: list[EdgeOut]
    page: int
    page_size: int
    total: int


class EdgeCurationRequest(BaseModel):
    status: EdgeStatus
    note: str | None = Field(default=None, max_length=2000)


# ---------------------------------------------------------------------------
# Upsert input models (internal, used by services/graph.py)
# ---------------------------------------------------------------------------


class AliasInput(BaseModel):
    alias: str
    normalized_alias: str
    source: Literal[
        "canonical", "config", "repo", "module", "match-rule", "manual"
    ]


class NodeUpsertInput(BaseModel):
    id: str
    type: str
    name: str
    repo_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    aliases: list[AliasInput] = Field(default_factory=list)


class EdgeUpsertInput(BaseModel):
    source_id: str
    target_id: str
    type: EdgeType
    evidence: list[EvidenceItem] = Field(default_factory=list)
    scan_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Query / filter params
# ---------------------------------------------------------------------------


class GraphQueryParams(BaseModel):
    root_node_id: str | None = None
    depth: int = Field(default=1, ge=1, le=3)
    node_types: str | None = None  # comma-separated
    edge_types: str | None = None  # comma-separated
    status: EdgeStatus | None = None
    confidence: Confidence | None = None
    repo_id: str | None = None
    scan_id: str | None = None
    q: str | None = None
    include_evidence: bool = False
    max_nodes: int = Field(default=250, ge=1, le=500)

    def parsed_node_types(self) -> list[str] | None:
        if self.node_types is None:
            return None
        return [t.strip() for t in self.node_types.split(",") if t.strip()]

    def parsed_edge_types(self) -> list[str] | None:
        if self.edge_types is None:
            return None
        return [t.strip() for t in self.edge_types.split(",") if t.strip()]


class NodeQueryParams(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=25, ge=1, le=100)
    type: str | None = None
    repo_id: str | None = None
    q: str | None = None


class EdgeQueryParams(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=25, ge=1, le=100)
    type: EdgeType | None = None
    status: EdgeStatus | None = None
    confidence: Confidence | None = None
    source_id: str | None = None
    target_id: str | None = None
    scan_id: str | None = None
    include_evidence: bool = False


class NeighborParams(BaseModel):
    direction: NeighborDirection = "both"
    edge_types: list[str] | None = None
    depth: int = Field(default=1, ge=1, le=3)


class NodeSearchParams(BaseModel):
    q: str | None = None
    type: str | None = None
    repo_id: str | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=50, ge=1, le=200)


class ExportQueryParams(BaseModel):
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


# ---------------------------------------------------------------------------
# Subgraph / neighbor responses
# ---------------------------------------------------------------------------


class SubgraphResponse(BaseModel):
    nodes: list[NodeOut]
    edges: list[EdgeOut]
    truncated: bool = False
    total_nodes_matched: int = 0


class NeighborResponse(BaseModel):
    root: str  # node ID
    nodes: list[NodeOut]
    edges: list[EdgeOut]
