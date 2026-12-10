"""Pytest configuration and fixtures for devbridge tests."""
import os
import sys
from collections.abc import AsyncGenerator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_SRC_DIR = os.path.join(_PROJECT_ROOT, "src")
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

# Set test DATABASE_URL before importing app modules
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"

from devbridge.async_database import AsyncSessionLocal, async_engine, get_async_session, init_db  # noqa: E402
from devbridge.main import create_app  # noqa: E402
from devbridge.models import Base  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _setup_database() -> None:
    """Ensure test DATABASE_URL is set for all tests."""
    pass  # Already set via os.environ above


@pytest.fixture(scope="function")
async def async_session() -> AsyncGenerator[AsyncSession, None]:
    """Create a fresh async session for each test, with tables created."""
    # Create tables in the in-memory SQLite database
    async with async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as session:
        yield session

    # Tables are dropped when the in-memory DB is discarded


@pytest.fixture(scope="function")
async def async_client(async_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Create an AsyncClient with dependency override for the test session."""
    app = create_app()

    async def override_get_async_session() -> AsyncGenerator[AsyncSession, None]:
        yield async_session

    app.dependency_overrides[get_async_session] = override_get_async_session

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client

    app.dependency_overrides.clear()


@pytest.fixture(scope="function")
async def test_app() -> FastAPI:
    """Create a fresh FastAPI app instance for testing."""
    return create_app()