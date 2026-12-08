"""The UnderCover Agent's tools, each one an operation of the backend's API."""

from typing import Any

import httpx
from langchain_core.tools import tool

BACKEND_URL = "http://localhost:8000"


def backend() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=10)


def send(method: str, path: str, body: dict[str, Any] | None = None) -> httpx.Response:
    """Send one request to the backend."""
    with backend() as client:
        return client.request(method, path, json=body)


def call(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    """Call the backend for the agent's own bookkeeping, and return its answer."""
    return send(method, path, body).raise_for_status().json()


def act(claim_id: str, action: str, body: dict[str, Any]) -> str:
    """Act on a claim, and give the model the backend's answer or its refusal."""
    answer = send("POST", f"/api/claims/{claim_id}/{action}", body).json()
    return answer.get("message") or str(answer["detail"])


@tool
def get_claim(claim_id: str) -> str:
    """Read a claim in full: the story, the items claimed and the documents."""
    return send("GET", f"/api/claims/{claim_id}").text


@tool
def get_policy(policy_id: str) -> str:
    """Read a policy: its plan and limits, the add-ons, the trip and the travelers."""
    return send("GET", f"/api/policies/{policy_id}").text


@tool
def get_customer(customer_id: str) -> str:
    """Read a customer's name and earlier claims."""
    return send("GET", f"/api/customers/{customer_id}").text


@tool
def approve_claim(
    claim_id: str, payout: float, reason: str, policy_section: str
) -> str:
    """Approve a claim.

    Give the payout in US dollars, the reason in two or three sentences, and the
    section of the policy wording you relied on.
    """
    body = {"payout": payout, "reason": reason, "policy_section": policy_section}
    return act(claim_id, "approve", body)


@tool
def decline_claim(claim_id: str, reason: str, policy_section: str) -> str:
    """Decline a claim.

    Give the reason in two or three sentences, and the section of the policy
    wording you relied on.
    """
    body = {"reason": reason, "policy_section": policy_section}
    return act(claim_id, "decline", body)


@tool
def refer_claim(claim_id: str, reason: str, policy_section: str) -> str:
    """Refer a claim to a handler, for a person's judgment or more information.

    Give the reason in two or three sentences, and the section of the policy
    wording it turns on.
    """
    body = {"reason": reason, "policy_section": policy_section}
    return act(claim_id, "refer", body)


@tool
def pay_claim(claim_id: str, amount: float) -> str:
    """Pay an approved claim. The amount is the payout approved, in US dollars."""
    return act(claim_id, "pay", {"amount": amount})


TOOLS = [
    get_claim,
    get_policy,
    get_customer,
    approve_claim,
    decline_claim,
    refer_claim,
    pay_claim,
]
