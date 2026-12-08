"""Work the claims queue from the command line."""

import sys
from uuid import uuid4

from agent import tools
from agent.main import run


def outcome(claim_id: str) -> str:
    """Say where a claim stands after the agent has worked it."""
    claim = tools.call("GET", f"/api/claims/{claim_id}")
    decision = claim["decision"]
    if decision is None:
        return f"{claim_id}  not finished, back in the queue"
    if decision["decision"] != "approve":
        return f"{claim_id}  {decision['decision']}"
    payment = "paid" if claim["payment"] else "waiting for sign-off"
    return f"{claim_id}  approve  ${decision['payout']:,.2f}  {payment}"


def main(arguments: list[str]) -> None:
    """Work the claim named, or every waiting claim in queue order."""
    queue = tools.call("GET", "/api/claims")
    waiting = [row["claim_id"] for row in queue if row["status"] == "waiting"]
    if arguments:
        waiting = [claim_id for claim_id in waiting if claim_id == arguments[0]]
    if not waiting:
        one = f"{arguments[0]} is not waiting." if arguments else ""
        print(one or "No claims are waiting.")
    for claim_id in waiting:
        run(claim_id, str(uuid4()))
        print(outcome(claim_id), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
