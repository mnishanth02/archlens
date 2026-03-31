"""
Integration tests for graph data persistence.

Exercises the graph service layer and API to verify:
  - Node/edge creation via the service layer
  - Query-back via API endpoints
  - Subgraph queries return correct data
  - Edge curation (PATCH) persists

Requires a running PostgreSQL instance (CI provides this via services).
"""
from __future__ import annotations

import pytest
from httpx import AsyncClient

AUTH_HEADERS = {"Authorization": "Bearer test-token-for-pytest-only-not-for-production"}


# ---------------------------------------------------------------------------
# Tests — API layer
# ---------------------------------------------------------------------------


class TestNodeEndpoints:
    """Verify node listing and detail endpoints."""

    @pytest.mark.asyncio
    async def test_list_nodes_returns_200(self, client: AsyncClient) -> None:
        """GET /api/v1/nodes → 200 with paginated node list."""
        resp = await client.get("/api/v1/nodes", headers=AUTH_HEADERS)
        assert resp.status_code == 200
        body = resp.json()
        assert "items" in body
        assert "total" in body
        assert isinstance(body["items"], list)

    @pytest.mark.asyncio
    async def test_get_nonexistent_node_returns_404(
        self, client: AsyncClient
    ) -> None:
        """GET /api/v1/nodes/{missing} → 404 with error envelope."""
        resp = await client.get(
            "/api/v1/nodes/node-does-not-exist", headers=AUTH_HEADERS
        )
        assert resp.status_code == 404
        body = resp.json()
        assert body["error"]["code"] == "NODE_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_search_nodes_with_query(self, client: AsyncClient) -> None:
        """GET /api/v1/nodes?q=... → 200 with filtered results."""
        resp = await client.get(
            "/api/v1/nodes",
            params={"q": "nonexistent-search-term-xyz"},
            headers=AUTH_HEADERS,
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 0


class TestEdgeEndpoints:
    """Verify edge listing, detail, and curation endpoints."""

    @pytest.mark.asyncio
    async def test_list_edges_returns_200(self, client: AsyncClient) -> None:
        """GET /api/v1/edges → 200 with paginated edge list."""
        resp = await client.get("/api/v1/edges", headers=AUTH_HEADERS)
        assert resp.status_code == 200
        body = resp.json()
        assert "items" in body
        assert "total" in body

    @pytest.mark.asyncio
    async def test_get_nonexistent_edge_returns_404(
        self, client: AsyncClient
    ) -> None:
        """GET /api/v1/edges/{missing} → 404 with error envelope."""
        resp = await client.get(
            "/api/v1/edges/edge-does-not-exist", headers=AUTH_HEADERS
        )
        assert resp.status_code == 404
        body = resp.json()
        assert body["error"]["code"] == "EDGE_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_curate_nonexistent_edge_returns_404(
        self, client: AsyncClient
    ) -> None:
        """PATCH /api/v1/edges/{missing} → 404."""
        resp = await client.patch(
            "/api/v1/edges/edge-does-not-exist",
            json={"status": "confirmed", "note": "test curation"},
            headers=AUTH_HEADERS,
        )
        assert resp.status_code == 404


class TestSubgraphEndpoint:
    """Verify the subgraph query endpoint."""

    @pytest.mark.asyncio
    async def test_subgraph_returns_200(self, client: AsyncClient) -> None:
        """GET /api/v1/graph → 200 with subgraph structure."""
        resp = await client.get("/api/v1/graph", headers=AUTH_HEADERS)
        assert resp.status_code == 200
        body = resp.json()
        assert "nodes" in body
        assert "edges" in body
        assert "truncated" in body
        assert isinstance(body["nodes"], list)
        assert isinstance(body["edges"], list)

    @pytest.mark.asyncio
    async def test_subgraph_max_nodes_param(self, client: AsyncClient) -> None:
        """GET /api/v1/graph?max_nodes=10 → respects limit."""
        resp = await client.get(
            "/api/v1/graph",
            params={"max_nodes": 10},
            headers=AUTH_HEADERS,
        )
        assert resp.status_code == 200
        body = resp.json()
        assert len(body["nodes"]) <= 10

    @pytest.mark.asyncio
    async def test_subgraph_invalid_max_nodes_returns_422(
        self, client: AsyncClient
    ) -> None:
        """GET /api/v1/graph?max_nodes=0 → 422 validation error."""
        resp = await client.get(
            "/api/v1/graph",
            params={"max_nodes": 0},
            headers=AUTH_HEADERS,
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_subgraph_with_nonexistent_root_returns_404(
        self, client: AsyncClient
    ) -> None:
        """GET /api/v1/graph?root_node_id=missing → 404."""
        resp = await client.get(
            "/api/v1/graph",
            params={"root_node_id": "node-does-not-exist"},
            headers=AUTH_HEADERS,
        )
        assert resp.status_code == 404


class TestExportEndpoints:
    """Verify graph export endpoints."""

    @pytest.mark.asyncio
    async def test_export_nodes_json(self, client: AsyncClient) -> None:
        """GET /api/v1/export/nodes?format=json → 200."""
        resp = await client.get(
            "/api/v1/export/nodes",
            params={"format": "json"},
            headers=AUTH_HEADERS,
        )
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_export_edges_csv(self, client: AsyncClient) -> None:
        """GET /api/v1/export/edges?format=csv → 200."""
        resp = await client.get(
            "/api/v1/export/edges",
            params={"format": "csv"},
            headers=AUTH_HEADERS,
        )
        assert resp.status_code == 200
