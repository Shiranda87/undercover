"""What the queue agent's tools and middleware share during one run."""

from collections.abc import Callable
from dataclasses import dataclass, field

from agent import api


@dataclass
class RunContext:
    """One run of the queue: its cap, how to work a claim, and the claims tried."""

    run_id: int
    max_claims: int
    work_claim: Callable[[str], str]
    tried: set[str] = field(default_factory=set)

    def may_work(self, claim_id: str) -> bool:
        """A claim already tried may be tried again; a new one only under the cap."""
        return claim_id in self.tried or len(self.tried) < self.max_claims

    def missed(self) -> list[str]:
        """Return the waiting claims this run may still work."""
        return [
            claim["claim_id"]
            for claim in api.list_claims()
            if claim["status"] == "waiting" and self.may_work(claim["claim_id"])
        ]
