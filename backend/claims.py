"""The rules for working a claim."""

import json
import sqlite3
from typing import Any

from fastapi import HTTPException


def find(connection: sqlite3.Connection, claim_id: str) -> sqlite3.Row:
    """Return a claim's row, or refuse if there is no such claim."""
    query = "SELECT * FROM claims WHERE claim_id = ?"
    row = connection.execute(query, (claim_id,)).fetchone()
    if row is None:
        raise HTTPException(404, f"No claim {claim_id}")
    return row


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
    return {
        **json.loads(row["record"]),
        "status": row["status"],
        "decision": decision,
        "payment": payment,
        "sign_off": sign_off(connection, row),
    }


def sign_off(connection: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any] | None:
    """Return who signed off a claim's payout, if anyone has."""
    if row["signed_off_by"] is None:
        return None
    query = "SELECT record FROM handlers WHERE handler_id = ?"
    handler = connection.execute(query, (row["signed_off_by"],)).fetchone()
    return {
        "handler_id": row["signed_off_by"],
        "name": json.loads(handler["record"])["name"],
        "signed_off_at": row["signed_off_at"],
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
