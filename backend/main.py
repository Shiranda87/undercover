"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, closing
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException

from backend import claims, db
from backend.seed import seed


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Build the database from data/ the first time the backend starts."""
    with closing(db.connect()) as connection:
        if not db.is_seeded(connection):
            seed(connection)
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)


def database() -> Iterator[sqlite3.Connection]:
    """Open the database for one request, and keep its changes if it succeeds."""
    with closing(db.connect()) as connection:
        yield connection
        connection.commit()


Database = Annotated[sqlite3.Connection, Depends(database)]


def record(row: sqlite3.Row | None, name: str) -> dict[str, Any]:
    """Return a stored record, or refuse if there is none."""
    if row is None:
        raise HTTPException(404, f"No {name}")
    return json.loads(row["record"])


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims(connection: Database) -> list[dict[str, Any]]:
    """List the claims queue in order, with where each claim stands."""
    return claims.queue(connection)


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str, connection: Database) -> dict[str, Any]:
    """Read a claim in full, with its status, decision, payment and sign-off."""
    return claims.view(connection, claim_id)


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str, connection: Database) -> dict[str, Any]:
    """Read a policy, with the limits of its plan."""
    query = "SELECT record FROM policies WHERE policy_id = ?"
    row = connection.execute(query, (policy_id,)).fetchone()
    policy = record(row, f"policy {policy_id}")
    plans = json.loads(db.setting(connection, "plans"))["plans"]
    limits = next(plan for plan in plans if plan["plan"] == policy["plan"])
    return {**policy, "limits": limits}


@app.get("/api/customers/{customer_id}", operation_id="get_customer")
def get_customer(customer_id: str, connection: Database) -> dict[str, Any]:
    """Read a customer's name and claim history."""
    query = "SELECT record FROM customers WHERE customer_id = ?"
    row = connection.execute(query, (customer_id,)).fetchone()
    customer = record(row, f"customer {customer_id}")
    shown = ("customer_id", "name", "customer_since", "previous_claims")
    return {key: customer[key] for key in shown}


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers(connection: Database) -> list[dict[str, Any]]:
    """List the claims handlers."""
    shown = ("handler_id", "name", "role", "can_approve_over_limit")
    rows = connection.execute("SELECT record FROM handlers ORDER BY handler_id")
    handlers = [json.loads(row["record"]) for row in rows]
    return [{key: handler[key] for key in shown} for handler in handlers]


@app.get("/api/policy-wording", operation_id="get_policy_wording")
def get_policy_wording(connection: Database) -> dict[str, str]:
    """Read the policy wording."""
    return {"text": db.setting(connection, "policy_wording")}
