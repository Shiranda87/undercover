from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from agent import tools
from backend.main import app


@pytest.fixture
def client(tmp_path, monkeypatch) -> Iterator[TestClient]:
    """The backend on a fresh database, with the agent's tools pointed at it."""
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "undercover.db"))
    monkeypatch.setattr(tools, "backend", lambda: TestClient(app))
    with TestClient(app) as test_client:
        yield test_client
