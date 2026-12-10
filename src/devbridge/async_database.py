"""Async SQLAlchemy engine/session for FastAPI lifespan."""
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from devbridge.config import settings

# Convert postgresql:// to postgresql+asyncpg:// for async engine
async_db_url = settings.DATABASE_URL.replace("postgresql://", "postgresql+asyncpg://")

async_engine = create_async_engine(
    async_db_url,
    pool_pre_ping=True,
)

AsyncSessionLocal = async_sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


async def get_async_session() -> AsyncSession:
    """FastAPI dependency for async DB session."""
    async with AsyncSessionLocal() as session:
        yield session


async def init_db() -> None:
    """Create all tables (dev/test only — use Alembic in prod)."""
    from devbridge.models import Base  # noqa: PLC0415

    async with async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def close_db() -> None:
    """Dispose engine on shutdown."""
    await async_engine.dispose()