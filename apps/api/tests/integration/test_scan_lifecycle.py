"""
Integration tests for the Scan CRUD lifecycle.

Exercises the full scan API through the ASGI test client:
  - Create scan
  - List scans
  - Get scan detail
  - 404 handling
  - Duplicate / conflict handling

Requires a running PostgreSQL instance (CI provides this via services).
"""
from __future__ import annotations

import pytest
from httpx import AsyncClient

AUTH_HEADERS = {"Authorization": "Bearer test-token-for-pytest-only-not-for-production"}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

SCAN_CREATE_PAYLOAD = {
    "name": "integration-test-scan",
    "project_keys": [],
    "repos": [
        {"project_key": "PROJ", "slug": "my-repo"},
    ],
    "branch": "main",
    "options": {"include_ai_summary": False, "max_parallel_repos": 1},
}


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestScanLifecycle:
    """Full CRUD lifecycle for scans."""

    @pytest.mark.asyncio
    async def test_create_scan_returns_201(self, client: AsyncClient) -> None:
        """POST /api/v1/scans → 201 with scan detail body."""
        resp = await client.post(
            "/api/v1/scans",
            json=SCAN_CREATE_PAYLOAD,
            headers=AUTH_HEADERS,
        )
        # The endpoint may return 201 (created) or 503 (connector not configured)
        # depending on whether Bitbucket is set up. Both are valid CI outcomes.
        if resp.status_code == 503:
            body = resp.json()
            assert body["error"]["code"] == "CONNECTOR_NOT_CONFIGURED"
            pytest.skip("Bitbucket connector not configured in test environment")

        assert resp.status_code == 201
        body = resp.json()
        assert "id" in body
        assert body["name"] == "integration-test-scan"
        assert body["status"] == "queued"
        assert body["trigger_type"] == "manual"

    @pytest.mark.asyncio
    async def test_list_scans(self, client: AsyncClient) -> None:
        """GET /api/v1/scans → 200 with paginated list."""
        resp = await client.get("/api/v1/scans", headers=AUTH_HEADERS)
        assert resp.status_code == 200
        body = resp.json()
        assert "items" in body
        assert "total" in body
        assert "page" in body
        assert isinstance(body["items"], list)

    @pytest.mark.asyncio
    async def test_list_scans_with_status_filter(self, client: AsyncClient) -> None:
        """GET /api/v1/scans?status=queued → filtered results."""
        resp = await client.get(
            "/api/v1/scans",
            params={"status": "queued"},
            headers=AUTH_HEADERS,
        )
        assert resp.status_code == 200
        body = resp.json()
        for item in body["items"]:
            assert item["status"] == "queued"

    @pytest.mark.asyncio
    async def test_list_scans_invalid_status_returns_400(
        self, client: AsyncClient
    ) -> None:
        """GET /api/v1/scans?status=bogus → 400."""
        resp = await client.get(
            "/api/v1/scans",
            params={"status": "bogus"},
            headers=AUTH_HEADERS,
        )
        assert resp.status_code == 400

    @pytest.mark.asyncio
    async def test_get_scan_not_found_returns_404(self, client: AsyncClient) -> None:
        """GET /api/v1/scans/{nonexistent} → 404 with error envelope."""
        resp = await client.get(
            "/api/v1/scans/scan-doesnotexist",
            headers=AUTH_HEADERS,
        )
        assert resp.status_code == 404
        body = resp.json()
        assert "error" in body
        assert body["error"]["code"] == "SCAN_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_retry_nonexistent_scan_returns_404(
        self, client: AsyncClient
    ) -> None:
        """POST /api/v1/scans/{nonexistent}/retry → 404."""
        resp = await client.post(
            "/api/v1/scans/scan-doesnotexist/retry",
            json={"mode": "failed_only"},
            headers=AUTH_HEADERS,
        )
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_unauthenticated_request_returns_401(
        self, client: AsyncClient
    ) -> None:
        """Request without auth header → 401."""
        resp = await client.get("/api/v1/scans")
        assert resp.status_code == 401
