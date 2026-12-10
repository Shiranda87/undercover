"""Runs of the queue, each with its cap, to-do list and summary."""

import json
import sqlite3

from fastapi import APIRouter, HTTPException

from backend.claims import release
from backend.database import Database, now
from backend.models import FinishRequest, Run, RunRequest, TodosRequest

router = APIRouter()


def find_run(db: sqlite3.Connection, run_id: int) -> Run:
    """Return one run, or raise a 404."""
    row = db.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    if row is None:
        raise HTTPException(404, f"Run {run_id} not found")
    return Run(**dict(row) | {"todos": json.loads(row["todos"])})


def unfinished_run(db: sqlite3.Connection, run_id: int) -> Run:
    """Return a run that hasn't finished yet, or raise a 404 or 409."""
    run = find_run(db, run_id)
    if run.finished_at is not None:
        raise HTTPException(409, f"Run {run_id} has already finished")
    return run


@router.post("/runs", operation_id="start_run")
def start_run(request: RunRequest, db: Database) -> Run:
    """Start a run of the queue, first releasing claims a crashed run left behind."""
    stuck = db.execute(
        "SELECT claim_id FROM claim_view"
        " WHERE status = 'in_progress' AND decision IS NULL"
    ).fetchall()
    for row in stuck:
        release(db, row["claim_id"], "Left in progress by an earlier run")
    run_id = db.execute(
        "INSERT INTO runs (max_claims, started_at, todos) VALUES (?, ?, '[]')"
        " RETURNING run_id",
        (request.max_claims, now()),
    ).fetchone()[0]
    return find_run(db, run_id)


@router.get("/runs/current", operation_id="get_current_run")
def get_current_run(db: Database) -> Run:
    """Get the latest run of the queue, with its to-do list and summary."""
    row = db.execute("SELECT max(run_id) FROM runs").fetchone()
    if row[0] is None:
        raise HTTPException(404, "No run yet")
    return find_run(db, row[0])


@router.put("/runs/{run_id}/todos", operation_id="update_todos")
def update_todos(run_id: int, request: TodosRequest, db: Database) -> Run:
    """Replace a run's to-do list with the whole list as it now stands."""
    unfinished_run(db, run_id)
    todos = json.dumps([todo.model_dump() for todo in request.todos])
    db.execute("UPDATE runs SET todos = ? WHERE run_id = ?", (todos, run_id))
    return find_run(db, run_id)


@router.post("/runs/{run_id}/finish", operation_id="finish_run")
def finish_run(run_id: int, request: FinishRequest, db: Database) -> Run:
    """Finish a run with a short summary for the handlers."""
    unfinished_run(db, run_id)
    db.execute(
        "UPDATE runs SET finished_at = ?, summary = ? WHERE run_id = ?",
        (now(), request.summary, run_id),
    )
    return find_run(db, run_id)
