"""The UnderCover database, in SQLite."""

import os
import sqlite3
from pathlib import Path

SCHEMA = """
DROP TABLE IF EXISTS claims;
DROP TABLE IF EXISTS steps;
DROP TABLE IF EXISTS policies;
DROP TABLE IF EXISTS customers;
DROP TABLE IF EXISTS handlers;
DROP TABLE IF EXISTS settings;

CREATE TABLE claims (
    claim_id TEXT PRIMARY KEY,
    record TEXT NOT NULL,
    status TEXT NOT NULL,
    decision TEXT,
    payout REAL,
    reason TEXT,
    policy_section TEXT,
    decided_at TEXT,
    paid_amount REAL,
    paid_at TEXT,
    signed_off_by TEXT,
    signed_off_at TEXT
);
CREATE TABLE steps (
    step_id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL,
    title TEXT NOT NULL,
    detail TEXT NOT NULL,
    at TEXT NOT NULL
);
CREATE TABLE policies (policy_id TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE customers (customer_id TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE handlers (handler_id TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE settings (name TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


def connect() -> sqlite3.Connection:
    """Open the database named in UNDERCOVER_DB, or backend/undercover.db."""
    path = os.getenv("UNDERCOVER_DB") or Path(__file__).parent / "undercover.db"
    connection = sqlite3.connect(path, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    return connection


def is_seeded(connection: sqlite3.Connection) -> bool:
    """Say whether the tables have been built."""
    query = "SELECT 1 FROM sqlite_master WHERE name = 'claims'"
    return connection.execute(query).fetchone() is not None


def setting(connection: sqlite3.Connection, name: str) -> str:
    """Return one of the settings: the company, the plans or the policy wording."""
    query = "SELECT value FROM settings WHERE name = ?"
    return connection.execute(query, (name,)).fetchone()["value"]
