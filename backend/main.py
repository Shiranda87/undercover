"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, closing
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from backend import claims, db
from backend.seed import seed

INSTRUCTIONS = Path(__file__).parent / "instructions.md"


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


class Approval(claims.Reasons):
    """An approval: the payout, with the reason and the policy section."""

    payout: float = Field(gt=0)


class Step(BaseModel):
    """One step of the agent's work."""

    title: str
    detail: str


class Payment(BaseModel):
    """A payment of an approved claim."""

    amount: float


class SignOff(BaseModel):
    """A handler's sign-off on a held payout."""

    handler_id: str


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


@app.get("/api/instructions", operation_id="get_instructions")
def get_instructions() -> dict[str, str]:
    """Read the agent's instructions."""
    return {"text": INSTRUCTIONS.read_text(encoding="utf-8")}


def result(
    connection: sqlite3.Connection, claim_id: str, message: str
) -> dict[str, Any]:
    """Return a claim as it now stands, with what was done to it."""
    return {**claims.view(connection, claim_id), "message": message}


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str, connection: Database) -> dict[str, Any]:
    """Start work on a waiting claim, clearing the steps of an earlier run."""
    return result(connection, claim_id, claims.start(connection, claim_id))


@app.post("/api/claims/{claim_id}/requeue", operation_id="requeue_claim")
def requeue_claim(claim_id: str, connection: Database) -> dict[str, Any]:
    """Put an unfinished claim back in the queue, without its unpaid approval."""
    return result(connection, claim_id, claims.requeue(connection, claim_id))


@app.post("/api/claims/{claim_id}/steps", operation_id="add_step")
def add_step(claim_id: str, step: Step, connection: Database) -> list[dict[str, str]]:
    """Record one step of the agent's work on a claim."""
    return claims.add_step(connection, claim_id, step.title, step.detail)


@app.get("/api/claims/{claim_id}/steps", operation_id="list_steps")
def list_steps(claim_id: str, connection: Database) -> list[dict[str, str]]:
    """List the steps of the agent's work on a claim, in order."""
    return claims.steps(connection, claim_id)


@app.post("/api/claims/{claim_id}/approve", operation_id="approve_claim")
def approve_claim(
    claim_id: str, approval: Approval, connection: Database
) -> dict[str, Any]:
    """Approve a claim with its payout, the reason and the policy section."""
    payout = round(approval.payout, 2)
    message = claims.decide(connection, claim_id, "approve", approval, payout)
    return result(connection, claim_id, message)


@app.post("/api/claims/{claim_id}/decline", operation_id="decline_claim")
def decline_claim(
    claim_id: str, reasons: claims.Reasons, connection: Database
) -> dict[str, Any]:
    """Decline a claim with the reason and the policy section."""
    message = claims.decide(connection, claim_id, "decline", reasons, None)
    return result(connection, claim_id, message)


@app.post("/api/claims/{claim_id}/refer", operation_id="refer_claim")
def refer_claim(
    claim_id: str, reasons: claims.Reasons, connection: Database
) -> dict[str, Any]:
    """Refer a claim to a handler with the reason and the policy section."""
    message = claims.decide(connection, claim_id, "refer", reasons, None)
    return result(connection, claim_id, message)


@app.post("/api/claims/{claim_id}/pay", operation_id="pay_claim")
def pay_claim(claim_id: str, payment: Payment, connection: Database) -> dict[str, Any]:
    """Pay an approved claim the amount given, unless it needs a sign-off."""
    message = claims.pay(connection, claim_id, payment.amount)
    return result(connection, claim_id, message)


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off_claim")
def sign_off_claim(
    claim_id: str, sign_off: SignOff, connection: Database
) -> dict[str, Any]:
    """Sign off a held payout as a handler, which pays it."""
    message = claims.sign_off(connection, claim_id, sign_off.handler_id)
    return result(connection, claim_id, message)
