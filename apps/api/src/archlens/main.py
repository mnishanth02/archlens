"""
FastAPI application entry point.

Uses the modern lifespan API and app factory pattern for testability.
"""
from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from archlens.api.routes.graph import router as graph_router
from archlens.api.routes.health import router as health_router
from archlens.core.config import get_settings
from archlens.core.db import dispose_engine
from archlens.core.logging import configure_logging, get_logger, request_id_context


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = get_logger(__name__)

    logger.info("app_starting")
    _ = settings  # forces validation
    yield
    logger.info("app_stopping")
    await dispose_engine()


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="ArchLens API",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )

    @app.middleware("http")
    async def add_request_id(request: Request, call_next) -> Response:  # type: ignore[no-untyped-def]
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        token = request_id_context.set(request_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            request_id_context.reset(token)

    app.include_router(health_router, prefix="/api/v1")
    app.include_router(graph_router, prefix="/api/v1")

    from archlens.api.routes.scans import router as scans_router

    app.include_router(scans_router, prefix="/api/v1/scans", tags=["scans"])

    return app


app = create_app()
