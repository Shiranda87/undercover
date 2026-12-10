"""What the agent reads: its instructions, the claims manual and the wording."""

from pathlib import Path

from fastapi import APIRouter, HTTPException

from backend.database import Database
from backend.models import (
    DocumentName,
    Instructions,
    SearchResult,
    Section,
    SectionSummary,
)

HERE = Path(__file__).parent

router = APIRouter()


@router.get("/instructions", operation_id="get_instructions")
def get_instructions() -> Instructions:
    """Get the agent's instructions for running the queue and working a claim."""
    return Instructions(
        queue=(HERE / "instructions_queue.md").read_text(encoding="utf-8"),
        claim=(HERE / "instructions_claim.md").read_text(encoding="utf-8"),
    )


@router.get("/documents/search", operation_id="search_documents")
def search_documents(query: str, db: Database) -> list[SearchResult]:
    """Find the sections of the manual and the wording that hold every word."""
    words = query.lower().split()
    if not words:
        return []
    rows = db.execute("SELECT * FROM documents ORDER BY document, number")
    return [
        SearchResult(
            **dict(row),
            lines=[
                line
                for line in row["text"].splitlines()
                if any(word in line.lower() for word in words)
            ],
        )
        for row in rows
        if all(word in row["text"].lower() for word in words)
    ]


@router.get("/documents/{document}/sections", operation_id="list_sections")
def list_sections(document: DocumentName, db: Database) -> list[SectionSummary]:
    """List the numbered sections of the claims manual or the policy wording."""
    rows = db.execute(
        "SELECT * FROM documents WHERE document = ? ORDER BY number", (document,)
    ).fetchall()
    return [SectionSummary(**dict(row)) for row in rows]


@router.get("/documents/{document}/sections/{number}", operation_id="read_section")
def read_section(document: DocumentName, number: int, db: Database) -> Section:
    """Read one section of the claims manual or the policy wording in full."""
    row = db.execute(
        "SELECT * FROM documents WHERE document = ? AND number = ?",
        (document, number),
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"Section {number} of the {document} not found")
    return Section(**dict(row))
