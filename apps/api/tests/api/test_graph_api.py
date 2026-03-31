"""API tests for graph endpoint Phase 3 changes."""
from __future__ import annotations

import pytest
from httpx import AsyncClient

AUTH_HEADERS = {"Authorization": "Bearer test-token-for-pytest-only-not-for-production"}


@pytest.mark.asyncio
class TestEdgesEndpoint:
    async def test_include_evidence_query_param(self, client: AsyncClient):
        """Verify include_evidence query param is accepted."""
        resp = await client.get("/api/v1/edges", headers=AUTH_HEADERS)
        assert resp.status_code in (200, 401)

    async def test_include_evidence_true(self, client: AsyncClient):
        """Verify include_evidence=true is accepted."""
        resp = await client.get("/api/v1/edges?include_evidence=true", headers=AUTH_HEADERS)
        assert resp.status_code in (200, 401)


@pytest.mark.asyncio
class TestGraphEndpoint:
    async def test_max_nodes_param_accepted(self, client: AsyncClient):
        """Verify max_nodes query param is accepted."""
        resp = await client.get("/api/v1/graph?max_nodes=100", headers=AUTH_HEADERS)
        assert resp.status_code in (200, 401)

    async def test_max_nodes_validation_upper(self, client: AsyncClient):
        """max_nodes > 500 should be rejected."""
        resp = await client.get("/api/v1/graph?max_nodes=501", headers=AUTH_HEADERS)
        assert resp.status_code == 422

    async def test_max_nodes_validation_lower(self, client: AsyncClient):
        """max_nodes < 1 should be rejected."""
        resp = await client.get("/api/v1/graph?max_nodes=0", headers=AUTH_HEADERS)
        assert resp.status_code == 422

    async def test_subgraph_response_shape(self, client: AsyncClient):
        """Verify response includes truncated and total_nodes_matched fields."""
        resp = await client.get("/api/v1/graph", headers=AUTH_HEADERS)
        if resp.status_code == 200:
            data = resp.json()
            assert "truncated" in data
            assert "total_nodes_matched" in data


@pytest.mark.asyncio
class TestGraphExportEndpoint:
    async def test_max_nodes_validation_upper(self, client: AsyncClient):
        """max_nodes > 50000 should be rejected for exports."""
        resp = await client.get("/api/v1/export/graph?max_nodes=50001", headers=AUTH_HEADERS)
        assert resp.status_code == 422
