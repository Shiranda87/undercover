"""The UnderCover backend."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from backend import claims, documents, runs
from backend.database import database_path, is_current, seed


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Seed the database on startup if it doesn't exist yet, and refuse an old one."""
    path = database_path()
    if not path.exists():
        seed(path)
    if not is_current(path):
        raise RuntimeError(
            f"{path.name} was made by an earlier build and lacks tables or columns "
            "this one needs. Rebuild it with: uv run -m backend.seed"
        )
    yield


router = APIRouter()


@router.get("/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


app = FastAPI(title="UnderCover", lifespan=lifespan)
for routes in (router, claims.router, documents.router, runs.router):
    app.include_router(routes, prefix="/api")
