"""FastAPI application factory."""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from devbridge.async_database import close_db
from devbridge.routes import router as projects_router, task_router, execution_router
from devbridge.orchestrator_routes import orchestrator_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Note: Production should run Alembic migrations before startup.
    # init_db() is not called here; use `alembic upgrade head` instead.
    yield
    await close_db()


def create_app() -> FastAPI:
    app = FastAPI(title="devbridge", lifespan=lifespan)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(projects_router)
    app.include_router(task_router)
    app.include_router(execution_router)
    app.include_router(orchestrator_router)

    return app


app = create_app()