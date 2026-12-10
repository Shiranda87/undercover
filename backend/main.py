"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException

from backend.database import connect, database_path, seed
from backend.models import (
    Claim,
    ClaimSummary,
    Decision,
    DecisionRequest,
    FinishRequest,
    Handler,
    Instructions,
    Payment,
    PaymentRequest,
    Policy,
    PreviousClaim,
    ReleaseRequest,
    Run,
    RunRequest,
    SearchResult,
    Section,
    SectionSummary,
    SignOffRequest,
    StartRequest,
    Step,
    StepRequest,
    TodosRequest,
)

HERE = Path(__file__).parent
MAX_ATTEMPTS = 2


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Seed the database on startup if it doesn't exist yet."""
    if not database_path().exists():
        seed(database_path())
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)


def database() -> Iterator[sqlite3.Connection]:
    """Open the database for one request and commit if the request succeeds."""
    with closing(connect()) as connection, connection:
        yield connection


Database = Annotated[sqlite3.Connection, Depends(database)]


def now() -> str:
    """Return the current time in UTC, to the second."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def dollars(amount: float) -> str:
    """Format an amount like $1,250.00."""
    return f"${amount:,.2f}"


def approval_limit(db: sqlite3.Connection) -> float:
    """Return the largest payout that can be paid without a handler's sign-off."""
    return db.execute("SELECT payout_approval_limit FROM settings").fetchone()[0]


def find_claim(db: sqlite3.Connection, claim_id: str) -> sqlite3.Row:
    """Return one claim's row, or raise a 404."""
    row = db.execute(
        "SELECT * FROM claim_view WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"Claim {claim_id} not found")
    return row


def to_summary(row: sqlite3.Row) -> ClaimSummary:
    """Build a claim's line in the queue from its row."""
    return ClaimSummary(
        **json.loads(row["record"])
        | {
            "status": row["status"],
            "customer_name": row["customer_name"],
            "decision": row["decision"],
            "payout": row["payout"],
        }
    )


def to_claim(row: sqlite3.Row) -> Claim:
    """Build a claim in full, with its decision and payment, from its row."""
    decision = None
    if row["decision"] is not None:
        decision = Decision(**{field: row[field] for field in Decision.model_fields})
    payment = None
    if row["paid_at"] is not None:
        payment = Payment(**{field: row[field] for field in Payment.model_fields})
    return Claim(
        **json.loads(row["record"])
        | {
            "status": row["status"],
            "customer_name": row["customer_name"],
            "thread_id": row["thread_id"],
            "attempts": row["attempts"],
            "decision": decision,
            "payment": payment,
        }
    )


def pay(
    db: sqlite3.Connection, claim_id: str, amount: float, signed_off_by: str | None
) -> Payment:
    """Record a payment on a claim."""
    payment = Payment(amount=amount, paid_at=now(), signed_off_by=signed_off_by)
    db.execute(
        "INSERT INTO payments VALUES (?, ?, ?, ?)",
        (claim_id, payment.amount, payment.paid_at, payment.signed_off_by),
    )
    return payment


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims(db: Database) -> list[ClaimSummary]:
    """List every claim in the queue, in id order."""
    rows = db.execute("SELECT * FROM claim_view ORDER BY claim_id").fetchall()
    return [to_summary(row) for row in rows]


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str, db: Database) -> Claim:
    """Get one claim in full: the story, the items claimed and the documents."""
    return to_claim(find_claim(db, claim_id))


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str, db: Database) -> Policy:
    """Get a policy: the plan, add-ons, purchase date, trip and travelers."""
    row = db.execute(
        "SELECT record FROM policies WHERE policy_id = ?", (policy_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"Policy {policy_id} not found")
    return Policy(**json.loads(row["record"]))


@app.get("/api/customers/{customer_id}/claims", operation_id="get_claim_history")
def get_claim_history(customer_id: str, db: Database) -> list[PreviousClaim]:
    """Get a customer's earlier claims, with the outcome and the amount paid."""
    row = db.execute(
        "SELECT record FROM customers WHERE customer_id = ?", (customer_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"Customer {customer_id} not found")
    return [
        PreviousClaim(**claim) for claim in json.loads(row["record"])["previous_claims"]
    ]


@app.get("/api/instructions", operation_id="get_instructions")
def get_instructions() -> Instructions:
    """Get the agent's instructions for running the queue and working a claim."""
    return Instructions(
        queue=(HERE / "instructions_queue.md").read_text(encoding="utf-8"),
        claim=(HERE / "instructions_claim.md").read_text(encoding="utf-8"),
    )


DOCUMENT_TITLES = {"manual": "Claims manual", "wording": "Policy wording"}


def check_document(document: str) -> None:
    """Raise a 404 unless the document is the manual or the wording."""
    if document not in DOCUMENT_TITLES:
        raise HTTPException(404, f"Document {document} not found")


@app.get("/api/documents/search", operation_id="search_documents")
def search_documents(query: str, db: Database) -> list[SearchResult]:
    """Find the sections of the manual and the wording that hold every word."""
    words = query.lower().split()
    results = []
    for row in db.execute("SELECT * FROM documents ORDER BY document, number"):
        text = row["text"].lower()
        if words and all(word in text for word in words):
            lines = [
                line
                for line in row["text"].splitlines()
                if any(word in line.lower() for word in words)
            ]
            results.append(
                SearchResult(
                    document=row["document"],
                    number=row["number"],
                    title=row["title"],
                    lines=lines,
                )
            )
    return results


@app.get("/api/documents/{document}/sections", operation_id="list_sections")
def list_sections(document: str, db: Database) -> list[SectionSummary]:
    """List the numbered sections of the claims manual or the policy wording."""
    check_document(document)
    rows = db.execute(
        "SELECT document, number, title FROM documents WHERE document = ?"
        " ORDER BY number",
        (document,),
    ).fetchall()
    return [SectionSummary(**dict(row)) for row in rows]


@app.get("/api/documents/{document}/sections/{number}", operation_id="read_section")
def read_section(document: str, number: int, db: Database) -> Section:
    """Read one section of the claims manual or the policy wording in full."""
    check_document(document)
    row = db.execute(
        "SELECT * FROM documents WHERE document = ? AND number = ?",
        (document, number),
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"Section {number} of {document} not found")
    return Section(**dict(row))


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers(db: Database) -> list[Handler]:
    """List the claims handlers."""
    rows = db.execute("SELECT * FROM handlers ORDER BY handler_id").fetchall()
    return [Handler(**dict(row)) for row in rows]


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str, request: StartRequest, db: Database) -> Claim:
    """Start work on a waiting claim, which moves it to in progress."""
    if find_claim(db, claim_id)["status"] != "waiting":
        raise HTTPException(409, f"Claim {claim_id} is not waiting")
    db.execute(
        "UPDATE claims SET status = 'in_progress', thread_id = ? WHERE claim_id = ?",
        (request.thread_id, claim_id),
    )
    return to_claim(find_claim(db, claim_id))


def add_step(db: sqlite3.Connection, claim_id: str, kind: str, content: str) -> Step:
    """Add one step to a started claim, under its current thread."""
    thread_id = find_claim(db, claim_id)["thread_id"]
    if thread_id is None:
        raise HTTPException(409, f"Claim {claim_id} has not been started")
    row = db.execute(
        "INSERT INTO steps (claim_id, thread_id, kind, content, created_at)"
        " VALUES (?, ?, ?, ?, ?) RETURNING *",
        (claim_id, thread_id, kind, content, now()),
    ).fetchone()
    return Step(**dict(row))


def release(db: sqlite3.Connection, claim_id: str, reason: str) -> None:
    """Put a failed claim back in the queue, or leave it for a handler."""
    claim = find_claim(db, claim_id)
    if claim["status"] != "in_progress" or claim["decision"] is not None:
        raise HTTPException(409, f"Claim {claim_id} is not in progress undecided")
    add_step(db, claim_id, "error", reason)
    attempts = claim["attempts"] + 1
    db.execute(
        "UPDATE claims SET status = ?, attempts = ? WHERE claim_id = ?",
        (
            "needs_handler" if attempts >= MAX_ATTEMPTS else "waiting",
            attempts,
            claim_id,
        ),
    )


@app.post("/api/claims/{claim_id}/release", operation_id="release_claim")
def release_claim(claim_id: str, request: ReleaseRequest, db: Database) -> Claim:
    """Put a claim that failed before its decision back in the queue."""
    release(db, claim_id, request.reason)
    return to_claim(find_claim(db, claim_id))


@app.post("/api/claims/{claim_id}/steps", operation_id="record_step")
def record_step(claim_id: str, request: StepRequest, db: Database) -> Step:
    """Record one step of the agent's work on a claim."""
    return add_step(db, claim_id, request.kind, request.content)


@app.get("/api/claims/{claim_id}/steps", operation_id="list_steps")
def list_steps(claim_id: str, db: Database) -> list[Step]:
    """List the steps of the agent's work on a claim, in order."""
    find_claim(db, claim_id)
    rows = db.execute(
        "SELECT * FROM steps WHERE claim_id = ? ORDER BY step_id", (claim_id,)
    ).fetchall()
    return [Step(**dict(row)) for row in rows]


@app.post("/api/claims/{claim_id}/decision", operation_id="record_decision")
def record_decision(claim_id: str, request: DecisionRequest, db: Database) -> Claim:
    """Record the decision on a claim; an approval over the limit waits for sign-off."""
    if find_claim(db, claim_id)["status"] != "in_progress":
        raise HTTPException(409, f"Claim {claim_id} is not in progress")
    payout = round(request.payout, 2)
    held = request.decision == "approve" and payout > approval_limit(db)
    db.execute(
        "INSERT INTO decisions VALUES (?, ?, ?, ?, ?, ?)",
        (claim_id, request.decision, payout, request.section, request.reason, now()),
    )
    db.execute(
        "UPDATE claims SET status = ? WHERE claim_id = ?",
        ("waiting_for_sign_off" if held else "decided", claim_id),
    )
    return to_claim(find_claim(db, claim_id))


@app.post("/api/claims/{claim_id}/payment", operation_id="pay_claim")
def pay_claim(claim_id: str, request: PaymentRequest, db: Database) -> Payment:
    """Pay an approved claim its payout, unless it needs a handler's sign-off."""
    claim = find_claim(db, claim_id)
    if claim["decision"] != "approve":
        raise HTTPException(409, f"Claim {claim_id} has not been approved")
    if claim["paid_at"] is not None:
        raise HTTPException(409, f"Claim {claim_id} has already been paid")
    if claim["status"] == "waiting_for_sign_off":
        raise HTTPException(
            403,
            f"A payout over {dollars(approval_limit(db))} needs a handler's sign-off",
        )
    if round(request.amount, 2) != claim["payout"]:
        raise HTTPException(
            422, f"The amount must be the approved payout of {dollars(claim['payout'])}"
        )
    return pay(db, claim_id, claim["payout"], None)


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off_claim")
def sign_off_claim(claim_id: str, request: SignOffRequest, db: Database) -> Claim:
    """Sign off a held payout as a handler, which pays it and decides the claim."""
    claim = find_claim(db, claim_id)
    if claim["status"] != "waiting_for_sign_off":
        raise HTTPException(409, f"Claim {claim_id} is not waiting for sign-off")
    row = db.execute(
        "SELECT * FROM handlers WHERE handler_id = ?", (request.handler_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"Handler {request.handler_id} not found")
    handler = Handler(**dict(row))
    if not handler.can_approve_over_limit:
        raise HTTPException(
            403,
            f"{handler.name} can't sign off payouts over {dollars(approval_limit(db))}",
        )
    pay(db, claim_id, claim["payout"], handler.name)
    db.execute("UPDATE claims SET status = 'decided' WHERE claim_id = ?", (claim_id,))
    return to_claim(find_claim(db, claim_id))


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


@app.post("/api/runs", operation_id="start_run")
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


@app.get("/api/runs/current", operation_id="get_current_run")
def get_current_run(db: Database) -> Run:
    """Get the latest run of the queue, with its to-do list and summary."""
    row = db.execute("SELECT max(run_id) FROM runs").fetchone()
    if row[0] is None:
        raise HTTPException(404, "No run yet")
    return find_run(db, row[0])


@app.put("/api/runs/{run_id}/todos", operation_id="update_todos")
def update_todos(run_id: int, request: TodosRequest, db: Database) -> Run:
    """Replace a run's to-do list with the whole list as it now stands."""
    unfinished_run(db, run_id)
    todos = json.dumps([todo.model_dump() for todo in request.todos])
    db.execute("UPDATE runs SET todos = ? WHERE run_id = ?", (todos, run_id))
    return find_run(db, run_id)


@app.post("/api/runs/{run_id}/finish", operation_id="finish_run")
def finish_run(run_id: int, request: FinishRequest, db: Database) -> Run:
    """Finish a run with a short summary for the handlers."""
    unfinished_run(db, run_id)
    db.execute(
        "UPDATE runs SET finished_at = ?, summary = ? WHERE run_id = ?",
        (now(), request.summary, run_id),
    )
    return find_run(db, run_id)
