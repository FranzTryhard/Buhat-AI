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
from devbridge.models import Base, ApiKey, User  # noqa: E402
from devbridge.auth import hash_api_key  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402


# Create a test engine with StaticPool for proper isolation
import tempfile
import os
import secrets

_test_db_fd, _test_db_path = tempfile.mkstemp(suffix='.db')
os.close(_test_db_fd)

_test_engine = create_async_engine(
    f"sqlite+aiosqlite:///{_test_db_path}",
    poolclass=StaticPool,
    connect_args={"check_same_thread": False},
)

_test_session_local = async_sessionmaker(
    bind=_test_engine,
    class_=AsyncSession,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


@pytest.fixture(scope="function")
async def test_session_factory() -> AsyncGenerator[async_sessionmaker, None]:
    """Provide the test session factory for workers with tables created."""
    # Create tables for this test
    async with _test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    yield _test_session_local
    
    # Don't drop tables here - async_session fixture manages table lifecycle


def _cleanup_test_db():
    """Clean up test database file."""
    try:
        os.unlink(_test_db_path)
    except OSError:
        pass


def create_test_api_key() -> tuple[str, ApiKey, User]:
    """Create a test API key for authentication with a superuser."""
    # Create a superuser with unique email
    import uuid
    unique_id = uuid.uuid4().hex[:8]
    user = User(
        email=f"test_{unique_id}@example.com",
        full_name="Test User",
        is_active=True,
        is_superuser=True,
    )
    
    # Generate unique API key
    random_part = secrets.token_urlsafe(32)
    full_key = f"buhat_test_{random_part}"
    key_hash = hash_api_key(full_key)
    prefix = full_key[:12]
    api_key = ApiKey(
        name="Test Key",
        key_hash=key_hash,
        prefix=prefix,
        is_active=True,
        owner=user,
    )
    return full_key, api_key, user


@pytest.fixture(scope="session", autouse=True)
def _cleanup_test_db_at_end():
    """Clean up test database file after all tests."""
    yield
    _cleanup_test_db()


@pytest.fixture(scope="function")
async def async_session() -> AsyncGenerator[AsyncSession, None]:
    """Create a fresh async session for each test, with tables created."""
    # Create tables in the in-memory SQLite database
    async with _test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with _test_session_local() as session:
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
async def auth_client(async_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Create an AsyncClient with authentication headers (superuser)."""
    app = create_app()

    # Create test API key with superuser
    full_key, api_key, user = create_test_api_key()
    async_session.add(user)
    async_session.add(api_key)
    await async_session.commit()

    async def override_get_async_session() -> AsyncGenerator[AsyncSession, None]:
        yield async_session

    app.dependency_overrides[get_async_session] = override_get_async_session

    # Add authorization header
    headers = {"Authorization": f"Bearer {full_key}"}

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers=headers,
    ) as client:
        yield client

    app.dependency_overrides.clear()


@pytest.fixture(scope="function")
async def test_app() -> FastAPI:
    """Create a fresh FastAPI app instance for testing."""
    return create_app()