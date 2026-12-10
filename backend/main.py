"""The UnderCover backend."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from backend import claims, documents, runs
from backend.database import database_path, seed


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Seed the database on startup if it doesn't exist yet."""
    if not database_path().exists():
        seed(database_path())
    yield


router = APIRouter()


@router.get("/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


app = FastAPI(title="UnderCover", lifespan=lifespan)
for routes in (router, claims.router, documents.router, runs.router):
    app.include_router(routes, prefix="/api")
