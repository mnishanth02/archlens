from __future__ import annotations

import pytest
from fastapi import HTTPException
from httpx import AsyncClient

AUTH_HEADERS = {"Authorization": "Bearer test-token-for-pytest-only-not-for-production"}


@pytest.mark.asyncio
class TestGlobalErrorEnvelopes:
    async def test_http_exception_is_wrapped_with_request_id(self, client: AsyncClient):
        request_id = "req-http-401"
        response = await client.get(
            "/api/v1/scans",
            headers={"X-Request-ID": request_id},
        )

        assert response.status_code == 401
        assert response.headers["X-Request-ID"] == request_id
        body = response.json()
        assert body["error"]["code"] == "HTTP_ERROR"
        assert body["error"]["message"] == "Missing Authorization header"
        assert body["error"]["request_id"] == request_id
        assert body["error"]["details"] == {}

    async def test_validation_error_is_wrapped_with_request_id(self, client: AsyncClient):
        request_id = "req-validation-422"
        response = await client.get(
            "/api/v1/graph?max_nodes=0",
            headers={**AUTH_HEADERS, "X-Request-ID": request_id},
        )

        assert response.status_code == 422
        assert response.headers["X-Request-ID"] == request_id
        body = response.json()
        assert body["error"]["code"] == "VALIDATION_ERROR"
        assert body["error"]["message"] == "Request validation failed"
        assert body["error"]["request_id"] == request_id
        assert "errors" in body["error"]["details"]
        assert body["error"]["details"]["errors"]

    async def test_http_exception_preserves_headers(self, app, client: AsyncClient):
        @app.get("/api/v1/test-http-header")
        async def test_http_header_route() -> None:
            raise HTTPException(
                status_code=429,
                detail="Rate limited",
                headers={"Retry-After": "30"},
            )

        response = await client.get("/api/v1/test-http-header")

        assert response.status_code == 429
        assert response.headers["Retry-After"] == "30"
        assert response.json()["error"]["message"] == "Rate limited"

    async def test_unknown_route_is_wrapped_with_error_envelope(self, client: AsyncClient):
        request_id = "req-missing-route"
        response = await client.get(
            "/api/v1/does-not-exist",
            headers={"X-Request-ID": request_id},
        )

        assert response.status_code == 404
        body = response.json()
        assert body["error"]["code"] == "HTTP_ERROR"
        assert body["error"]["message"] == "Not Found"
        assert body["error"]["request_id"] == request_id
