"""
Shared test fixtures for the ArchLens test suite.

Uses async fixtures with httpx.AsyncClient + ASGITransport.

NOTE: required ARCHLENS_* environment variables are set via os.environ before
any archlens modules are imported so that module-level code (e.g. create_app()
in main.py) does not fail at collection time when a .env file is absent.
"""
# ruff: noqa: E402  -- intentional: os.environ must be populated before archlens imports
from __future__ import annotations

import os

# --------------------------------------------------------------------------- #
# Provide dummy settings so archlens modules can be imported without a real   #
# .env file.  Tests that need a live database should override these values.   #
# --------------------------------------------------------------------------- #
os.environ.setdefault(
    "ARCHLENS_DB_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5432/archlens_test",
)
os.environ.setdefault(
    "ARCHLENS_MIGRATION_DB_URL",
    "postgresql+psycopg2://postgres:postgres@localhost:5432/archlens_test",
)
os.environ.setdefault("ARCHLENS_APP_TOKEN", "test-token-for-pytest-only-not-for-production")
os.environ.setdefault(
    "ARCHLENS_SETTINGS_ENCRYPTION_KEY",
    "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
)

from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from archlens.main import create_app

TEST_DATABASE_URL = "postgresql+asyncpg://postgres:postgres@localhost:5432/archlens_test"


@pytest_asyncio.fixture(scope="session")
async def test_engine():
    engine = create_async_engine(TEST_DATABASE_URL, echo=False, pool_pre_ping=True)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def db_session(test_engine) -> AsyncIterator[AsyncSession]:
    session_factory = async_sessionmaker(
        test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    async with session_factory() as session:
        yield session
        await session.rollback()


@pytest.fixture
def app():
    return create_app()


@pytest_asyncio.fixture
async def client(app) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        yield async_client
