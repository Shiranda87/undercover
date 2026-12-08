"""Build the database from UnderCover's records in data/."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from backend import db

DATA = Path(__file__).parent.parent / "data"


def read(name: str) -> str:
    """Read one of UnderCover's files."""
    return (DATA / name).read_text(encoding="utf-8")


def rows(name: str, key: str) -> list[tuple[str, str]]:
    """Return each record in a file as its id and its JSON."""
    records: list[dict[str, Any]] = json.loads(read(name))
    return [(record[key], json.dumps(record)) for record in records]


def seed(connection: sqlite3.Connection) -> str:
    """Rebuild every table from data/ and say what was loaded."""
    connection.executescript(db.SCHEMA)
    claims: list[dict[str, Any]] = json.loads(read("claims.json"))
    for claim in claims:
        del claim["status"]
    connection.executemany(
        "INSERT INTO claims (claim_id, record, status) VALUES (?, ?, 'waiting')",
        [(claim["claim_id"], json.dumps(claim)) for claim in claims],
    )
    policies = rows("policies.json", "policy_id")
    customers = rows("customers.json", "customer_id")
    handlers = rows("handlers.json", "handler_id")
    connection.executemany("INSERT INTO policies VALUES (?, ?)", policies)
    connection.executemany("INSERT INTO customers VALUES (?, ?)", customers)
    connection.executemany("INSERT INTO handlers VALUES (?, ?)", handlers)
    connection.executemany(
        "INSERT INTO settings VALUES (?, ?)",
        [
            ("company", read("company.json")),
            ("plans", read("plans.json")),
            ("policy_wording", read("policy_wording.md")),
        ],
    )
    connection.commit()
    return (
        f"Seeded {len(claims)} claims, {len(policies)} policies, "
        f"{len(customers)} customers and {len(handlers)} handlers."
    )


def main() -> None:
    """Reset the database, so every claim is waiting again."""
    with closing(db.connect()) as connection:
        print(seed(connection))


if __name__ == "__main__":
    main()
