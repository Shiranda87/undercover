"""UnderCover's own rules for the harness: settling a claim and reporting on it."""

from typing import Any

from agent import api


def outcome(claim: dict[str, Any]) -> str:
    """Describe a decided claim in one line, like CLM-1001  approve  $420.00."""
    decision = claim["decision"]
    line = f"{claim['claim_id']}  {decision['decision']}  ${decision['payout']:,.2f}"
    if claim["status"] == "waiting_for_sign_off":
        line += "  waiting for sign-off"
    return line


def settle(claim_id: str, error: str) -> str:
    """After a claim agent stops, leave the claim safe and report on it in one line.

    An undecided claim goes back in the queue, or to a handler on its second
    failure. A decision is never made again, and an approval within the limit
    that wasn't paid is paid once.
    """
    claim = api.get_claim(claim_id)
    decision = claim["decision"]
    if decision is None:
        if claim["status"] != "in_progress":
            return f"{claim_id}  not started: {error}"
        if api.release_claim(claim_id, error)["status"] == "needs_handler":
            return f"{claim_id}  failed twice, left for a handler: {error}"
        return f"{claim_id}  failed, back in the queue: {error}"
    unpaid = claim["status"] == "decided" and claim["payment"] is None
    if unpaid and decision["decision"] == "approve":
        api.pay_claim(claim_id, decision["payout"])
    return outcome(claim)


def source(section: dict[str, Any]) -> str:
    """Name a section the agent read, like Claims manual, section 9: Repeat claims."""
    return (
        f"{section['document_title']}, section {section['number']}: {section['title']}"
    )
