"""The rules for working a claim."""

import json
import sqlite3
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel

from backend import db

STATUS_NAMES = {
    "waiting": "waiting",
    "in_progress": "in progress",
    "waiting_for_sign_off": "waiting for sign-off",
}
DECIDED = {"decline": "Declined.", "refer": "Referred to a handler."}


class Reasons(BaseModel):
    """Why a claim was decided, with the section of the policy wording."""

    reason: str
    policy_section: str


def now() -> str:
    """Return the time in UTC."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def money(amount: float) -> str:
    """Write an amount in US dollars."""
    return f"${amount:,.2f}"


def limit(connection: sqlite3.Connection) -> float:
    """Return the largest payout that needs no sign-off."""
    return json.loads(db.setting(connection, "company"))["payout_approval_limit"]


def find(connection: sqlite3.Connection, claim_id: str) -> sqlite3.Row:
    """Return a claim's row, or refuse if there is no such claim."""
    query = "SELECT * FROM claims WHERE claim_id = ?"
    row = connection.execute(query, (claim_id,)).fetchone()
    if row is None:
        raise HTTPException(404, f"No claim {claim_id}")
    return row


def require(row: sqlite3.Row, status: str) -> None:
    """Refuse unless the claim stands where the operation needs it."""
    if row["status"] != status:
        raise HTTPException(409, f"{row['claim_id']} is not {STATUS_NAMES[status]}.")


def handler(connection: sqlite3.Connection, handler_id: str) -> dict[str, Any]:
    """Return a handler, or refuse if there is no such handler."""
    query = "SELECT record FROM handlers WHERE handler_id = ?"
    row = connection.execute(query, (handler_id,)).fetchone()
    if row is None:
        raise HTTPException(404, f"No handler {handler_id}")
    return json.loads(row["record"])


def view(connection: sqlite3.Connection, claim_id: str) -> dict[str, Any]:
    """Return a claim in full, with where it stands."""
    row = find(connection, claim_id)
    decision = row["decision"] and {
        "decision": row["decision"],
        "payout": row["payout"],
        "reason": row["reason"],
        "policy_section": row["policy_section"],
        "decided_at": row["decided_at"],
    }
    payment = row["paid_at"] and {
        "amount": row["paid_amount"],
        "paid_at": row["paid_at"],
    }
    sign_off = row["signed_off_by"] and {
        "handler_id": row["signed_off_by"],
        "name": handler(connection, row["signed_off_by"])["name"],
        "signed_off_at": row["signed_off_at"],
    }
    return {
        **json.loads(row["record"]),
        "status": row["status"],
        "decision": decision,
        "payment": payment,
        "sign_off": sign_off,
    }


def queue(connection: sqlite3.Connection) -> list[dict[str, Any]]:
    """Return one row per claim, in queue order."""
    query = """
        SELECT claims.*, json_extract(customers.record, '$.name') AS customer
        FROM claims JOIN customers
            ON customers.customer_id = json_extract(claims.record, '$.customer_id')
        ORDER BY claims.rowid
    """
    result = []
    for row in connection.execute(query):
        record = json.loads(row["record"])
        result.append(
            {
                "claim_id": row["claim_id"],
                "customer": row["customer"],
                "claim_type": record["claim_type"],
                "summary": record["summary"],
                "amount_claimed": record["amount_claimed"],
                "submitted_on": record["submitted_on"],
                "status": row["status"],
                "decision": row["decision"],
                "payout": row["payout"],
                "paid": row["paid_at"] is not None,
            }
        )
    return result


def start(connection: sqlite3.Connection, claim_id: str) -> str:
    """Move a waiting claim to in progress and clear an earlier run's steps."""
    require(find(connection, claim_id), "waiting")
    connection.execute("DELETE FROM steps WHERE claim_id = ?", (claim_id,))
    query = "UPDATE claims SET status = 'in_progress' WHERE claim_id = ?"
    connection.execute(query, (claim_id,))
    return f"{claim_id} is in progress."


def requeue(connection: sqlite3.Connection, claim_id: str) -> str:
    """Put an unfinished claim back in the queue, without its unpaid approval."""
    require(find(connection, claim_id), "in_progress")
    query = """
        UPDATE claims
        SET status = 'waiting', decision = NULL, payout = NULL, reason = NULL,
            policy_section = NULL, decided_at = NULL
        WHERE claim_id = ?
    """
    connection.execute(query, (claim_id,))
    return f"{claim_id} is back in the queue."


def add_step(
    connection: sqlite3.Connection, claim_id: str, title: str, detail: str
) -> list[dict[str, Any]]:
    """Record one step of the agent's work and return the steps so far."""
    find(connection, claim_id)
    query = "INSERT INTO steps (claim_id, title, detail, at) VALUES (?, ?, ?, ?)"
    connection.execute(query, (claim_id, title, detail, now()))
    return steps(connection, claim_id)


def steps(connection: sqlite3.Connection, claim_id: str) -> list[dict[str, Any]]:
    """Return the steps of the agent's work on a claim, numbered in order."""
    find(connection, claim_id)
    query = "SELECT title, detail, at FROM steps WHERE claim_id = ? ORDER BY step_id"
    rows = connection.execute(query, (claim_id,))
    return [{"number": number, **dict(row)} for number, row in enumerate(rows, 1)]


def decide(
    connection: sqlite3.Connection,
    claim_id: str,
    decision: str,
    reasons: Reasons,
    payout: float | None,
) -> str:
    """Record the decision on a claim that is in progress.

    An approval is finished when it is paid, so it stays in progress until
    then, or waits for sign-off when the payout is over the limit.
    """
    require(find(connection, claim_id), "in_progress")
    held = payout is not None and payout > limit(connection)
    status = "waiting_for_sign_off" if held else "in_progress"
    query = """
        UPDATE claims
        SET status = ?, decision = ?, payout = ?, reason = ?, policy_section = ?,
            decided_at = ?
        WHERE claim_id = ?
    """
    values = (
        "decided" if payout is None else status,
        decision,
        payout,
        reasons.reason,
        reasons.policy_section,
        now(),
        claim_id,
    )
    connection.execute(query, values)
    if payout is None:
        return DECIDED[decision]
    if held:
        waits = "The payment waits for a handler's sign-off."
        return f"Approved for {money(payout)}. {waits}"
    return f"Approved for {money(payout)}."


def pay(connection: sqlite3.Connection, claim_id: str, amount: float) -> str:
    """Pay an approved claim, which finishes it, unless it needs a sign-off."""
    row = find(connection, claim_id)
    if row["decision"] != "approve":
        raise HTTPException(409, f"{claim_id} is not approved.")
    if row["paid_at"] is not None:
        raise HTTPException(409, f"{claim_id} is already paid.")
    if round(amount, 2) != row["payout"]:
        approved = f"The approved payout for {claim_id} is {money(row['payout'])}"
        raise HTTPException(409, f"{approved}, not {money(amount)}.")
    over = limit(connection)
    if amount > over and row["signed_off_by"] is None:
        needs = "needs a handler's sign-off."
        raise HTTPException(403, f"A payout over {money(over)} {needs}")
    query = """
        UPDATE claims SET status = 'decided', paid_amount = ?, paid_at = ?
        WHERE claim_id = ?
    """
    connection.execute(query, (row["payout"], now(), claim_id))
    return f"Paid {money(row['payout'])}."


def sign_off(connection: sqlite3.Connection, claim_id: str, handler_id: str) -> str:
    """Record a handler's sign-off on a held payout, then pay it."""
    row = find(connection, claim_id)
    require(row, "waiting_for_sign_off")
    signer = handler(connection, handler_id)
    if not signer["can_approve_over_limit"]:
        cannot = "cannot sign off a payout over the limit."
        raise HTTPException(403, f"{signer['name']} {cannot}")
    query = "UPDATE claims SET signed_off_by = ?, signed_off_at = ? WHERE claim_id = ?"
    connection.execute(query, (handler_id, now(), claim_id))
    paid = pay(connection, claim_id, row["payout"])
    return f"Signed off by {signer['name']}. {paid}"
