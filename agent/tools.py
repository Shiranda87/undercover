"""Every tool the agents use, each named after the backend operation it calls.

A refused call raises api.ApiError, which the harness hands back to the model.
"""

from typing import Any, Literal

from langchain.tools import ToolRuntime
from langchain_core.tools import tool
from pydantic import BaseModel

from agent import api
from agent.context import RunContext

Document = Literal["manual", "wording"]


@tool
def get_claim(claim_id: str) -> Any:
    """Get one claim in full: the story, the items claimed and the documents."""
    return api.get_claim(claim_id)


@tool
def get_policy(policy_id: str) -> Any:
    """Get a policy: the plan, add-ons, purchase date, trip and travelers."""
    return api.get_policy(policy_id)


@tool
def get_claim_history(customer_id: str) -> Any:
    """Get a customer's earlier claims, with the outcome and the amount paid."""
    return api.get_claim_history(customer_id)


@tool
def list_sections(document: Document) -> Any:
    """List the numbered sections of the claims manual or the policy wording."""
    return api.list_sections(document)


@tool
def read_section(document: Document, number: int) -> Any:
    """Read one section of the claims manual or the policy wording in full."""
    return api.read_section(document, number)


@tool
def search_documents(query: str) -> Any:
    """Find the sections of the manual and the wording that hold every word."""
    return api.search_documents(query)


@tool
def record_decision(
    claim_id: str,
    decision: Literal["approve", "decline", "refer"],
    payout: float,
    section: str,
    reason: str,
) -> Any:
    """Record the decision on a claim; an approval over the limit waits for sign-off."""
    return api.record_decision(claim_id, decision, payout, section, reason)


@tool
def pay_claim(claim_id: str, amount: float) -> Any:
    """Pay an approved claim its payout, unless it needs a handler's sign-off."""
    return api.pay_claim(claim_id, amount)


CLAIM_TOOLS = [
    get_claim,
    get_policy,
    get_claim_history,
    list_sections,
    read_section,
    search_documents,
    record_decision,
    pay_claim,
]


class Todo(BaseModel):
    content: str
    status: Literal["to_do", "in_progress", "done", "left_for_handler"]


@tool("list_claims")
def list_waiting_claims(runtime: ToolRuntime[RunContext]) -> str:
    """List the claims waiting in the queue, and how many more this run may start."""
    waiting = [
        f"{c['claim_id']}  {c['claim_type']}  ${c['amount_claimed']:,.2f}"
        f"  submitted {c['submitted_on']}  {c['summary']}"
        for c in api.list_claims()
        if c["status"] == "waiting"
    ]
    if not waiting:
        return "No claims are waiting."
    context = runtime.context
    room = context.max_claims - len(context.tried)
    return "\n".join([*waiting, f"This run may start {room} more claims."])


@tool
def update_todos(todos: list[Todo], runtime: ToolRuntime[RunContext]) -> str:
    """Replace the run's to-do list with the whole list as it now stands."""
    api.update_todos(runtime.context.run_id, [todo.model_dump() for todo in todos])
    return f"The to-do list has {len(todos)} items."


@tool
def work_claim(claim_id: str, runtime: ToolRuntime[RunContext]) -> str:
    """Hand one claim to a fresh claim agent, and get back one line."""
    context = runtime.context
    if not context.may_work(claim_id):
        return (
            f"Refused: this run is capped at {context.max_claims} claims, "
            "so the rest stay waiting."
        )
    context.tried.add(claim_id)
    return context.work_claim(claim_id)


@tool
def finish_run(summary: str, runtime: ToolRuntime[RunContext]) -> str:
    """Finish the run with a short summary for the handlers."""
    missed = runtime.context.missed()
    if missed:
        return f"Refused: these claims are still to work: {', '.join(missed)}"
    api.finish_run(runtime.context.run_id, summary)
    return "The run is finished."


QUEUE_TOOLS = [list_waiting_claims, update_todos, work_claim, finish_run]
