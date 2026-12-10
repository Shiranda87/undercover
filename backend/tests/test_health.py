import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from backend.database import is_current
from backend.main import app


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_startup_seeds_a_missing_database(database):
    database.unlink()
    with TestClient(app) as started:
        assert started.get("/api/claims").status_code == 200
    assert is_current(database)


def test_startup_refuses_a_database_from_an_earlier_build(database):
    with closing(sqlite3.connect(database)) as connection:
        connection.execute("ALTER TABLE documents DROP COLUMN document_title")
    assert not is_current(database)
    with (
        pytest.raises(RuntimeError, match="uv run -m backend.seed"),
        TestClient(app),
    ):
        pass
