"""The UnderCover database, seeded from the business data in data/."""

import json
import os
import re
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

SCHEMA = """
CREATE TABLE settings (
    payout_approval_limit REAL NOT NULL
);
CREATE TABLE runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    max_claims INTEGER NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    todos TEXT NOT NULL,
    summary TEXT
);
CREATE TABLE handlers (
    handler_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    role TEXT NOT NULL,
    can_approve_over_limit INTEGER NOT NULL
);
CREATE TABLE customers (
    customer_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    record TEXT NOT NULL
);
CREATE TABLE policies (
    policy_id TEXT PRIMARY KEY,
    record TEXT NOT NULL
);
CREATE TABLE claims (
    claim_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL REFERENCES customers,
    record TEXT NOT NULL,
    status TEXT NOT NULL,
    thread_id TEXT,
    attempts INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE decisions (
    claim_id TEXT PRIMARY KEY REFERENCES claims,
    decision TEXT NOT NULL,
    payout REAL NOT NULL,
    section TEXT NOT NULL,
    reason TEXT NOT NULL,
    decided_at TEXT NOT NULL
);
CREATE TABLE payments (
    claim_id TEXT PRIMARY KEY REFERENCES claims,
    amount REAL NOT NULL,
    paid_at TEXT NOT NULL,
    signed_off_by TEXT
);
CREATE TABLE steps (
    step_id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL REFERENCES claims,
    thread_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE documents (
    document TEXT NOT NULL,
    document_title TEXT NOT NULL,
    number INTEGER NOT NULL,
    title TEXT NOT NULL,
    text TEXT NOT NULL,
    PRIMARY KEY (document, number)
);
CREATE VIEW claim_view AS
SELECT
    claims.claim_id, claims.record, claims.status, claims.thread_id,
    claims.attempts,
    customers.name AS customer_name,
    decisions.decision, decisions.payout, decisions.section, decisions.reason,
    decisions.decided_at,
    payments.amount, payments.paid_at, payments.signed_off_by
FROM claims
JOIN customers USING (customer_id)
LEFT JOIN decisions USING (claim_id)
LEFT JOIN payments USING (claim_id);
"""


def now() -> str:
    """Return the current time in UTC, to the second."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def database_path() -> Path:
    """Return the database file from UNDERCOVER_DB, or undercover.db at the root."""
    return Path(os.getenv("UNDERCOVER_DB", str(ROOT / "undercover.db")))


def connect() -> sqlite3.Connection:
    """Open the database, with rows that can be read by column name."""
    connection = sqlite3.connect(database_path(), check_same_thread=False)
    connection.row_factory = sqlite3.Row
    return connection


def database() -> Iterator[sqlite3.Connection]:
    """Open the database for one request and commit if the request succeeds."""
    with closing(connect()) as connection, connection:
        yield connection


Database = Annotated[sqlite3.Connection, Depends(database)]


def load(name: str) -> Any:
    """Read one of the JSON files in data/."""
    return json.loads((DATA / name).read_text(encoding="utf-8"))


DOCUMENTS = {
    "manual": ("Claims manual", "claims_manual.md"),
    "wording": ("Policy wording", "policy_wording.md"),
}
HEADING = re.compile(r"^## (\d+)\. (.+)$", re.MULTILINE)


def sections(text: str) -> list[tuple[int, str, str]]:
    """Split a document into its numbered sections: number, title and text."""
    headings = list(HEADING.finditer(text))
    ends = [h.start() for h in headings[1:]] + [len(text)]
    return [
        (int(h[1]), h[2], text[h.start() : end].strip())
        for h, end in zip(headings, ends, strict=True)
    ]


def columns(connection: sqlite3.Connection) -> dict[str, list[str]]:
    """List each table's columns, in order."""
    tables = connection.execute(
        "SELECT name FROM sqlite_master "
        "WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
    )
    return {
        table: [c[1] for c in connection.execute(f"PRAGMA table_info({table})")]
        for (table,) in tables.fetchall()
    }


def is_current(path: Path) -> bool:
    """Check that the database at path has the tables and columns the schema makes."""
    with closing(sqlite3.connect(":memory:")) as fresh:
        fresh.executescript(SCHEMA)
        expected = columns(fresh)
    with closing(sqlite3.connect(path)) as existing:
        found = columns(existing)
    return all(found.get(table) == names for table, names in expected.items())


def seed(path: Path) -> dict[str, int]:
    """Build a fresh database at path from data/ and count what it holds."""
    company = load("company.json")
    handlers = load("handlers.json")
    customers = load("customers.json")
    policies = load("policies.json")
    claims = load("claims.json")
    path.unlink(missing_ok=True)
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.executescript(SCHEMA)
        connection.execute(
            "INSERT INTO settings VALUES (?)",
            (company["payout_approval_limit"],),
        )
        connection.executemany(
            "INSERT INTO handlers VALUES (?, ?, ?, ?)",
            [
                (h["handler_id"], h["name"], h["role"], h["can_approve_over_limit"])
                for h in handlers
            ],
        )
        connection.executemany(
            "INSERT INTO customers VALUES (?, ?, ?)",
            [(c["customer_id"], c["name"], json.dumps(c)) for c in customers],
        )
        connection.executemany(
            "INSERT INTO policies VALUES (?, ?)",
            [(p["policy_id"], json.dumps(p)) for p in policies],
        )
        connection.executemany(
            "INSERT INTO claims VALUES (?, ?, ?, 'waiting', NULL, 0)",
            [(c["claim_id"], c["customer_id"], json.dumps(c)) for c in claims],
        )
        for document, (title, name) in DOCUMENTS.items():
            text = (DATA / name).read_text(encoding="utf-8")
            connection.executemany(
                "INSERT INTO documents VALUES (?, ?, ?, ?, ?)",
                [(document, title, *section) for section in sections(text)],
            )
    return {
        "claims": len(claims),
        "policies": len(policies),
        "customers": len(customers),
        "handlers": len(handlers),
    }
