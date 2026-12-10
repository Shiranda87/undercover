"""The UnderCover backend's API: every call the agent makes, in one place."""

from typing import Any

import httpx

BASE_URL = "http://localhost:8000/api"


class ApiError(Exception):
    """The backend refused a request, with its status and reason."""


def client() -> httpx.Client:
    """Return a client for the backend's API."""
    return httpx.Client(base_url=BASE_URL, timeout=30)


def call(method: str, path: str, **options: Any) -> Any:
    """Call one operation and return its JSON.

    Raise ApiError if the backend refuses the request (a 4xx with a reason), and
    httpx.HTTPStatusError for anything else, such as a 500 from the backend itself.
    """
    with client() as http:
        response = http.request(method, path, **options)
    if response.is_client_error:
        raise ApiError(f"{response.status_code}: {response.json()['detail']}")
    response.raise_for_status()
    return response.json()


def list_claims() -> Any:
    return call("GET", "/claims")


def get_claim(claim_id: str) -> Any:
    return call("GET", f"/claims/{claim_id}")


def get_policy(policy_id: str) -> Any:
    return call("GET", f"/policies/{policy_id}")


def get_claim_history(customer_id: str) -> Any:
    return call("GET", f"/customers/{customer_id}/claims")


def list_sections(document: str) -> Any:
    return call("GET", f"/documents/{document}/sections")


def read_section(document: str, number: int) -> Any:
    return call("GET", f"/documents/{document}/sections/{number}")


def search_documents(query: str) -> Any:
    return call("GET", "/documents/search", params={"query": query})


def get_instructions() -> Any:
    return call("GET", "/instructions")


def start_claim(claim_id: str, thread_id: str) -> Any:
    return call("POST", f"/claims/{claim_id}/start", json={"thread_id": thread_id})


def record_step(claim_id: str, kind: str, content: str) -> Any:
    body = {"kind": kind, "content": content}
    return call("POST", f"/claims/{claim_id}/steps", json=body)


def record_decision(
    claim_id: str, decision: str, payout: float, section: str, reason: str
) -> Any:
    body = {
        "decision": decision,
        "payout": payout,
        "section": section,
        "reason": reason,
    }
    return call("POST", f"/claims/{claim_id}/decision", json=body)


def pay_claim(claim_id: str, amount: float) -> Any:
    return call("POST", f"/claims/{claim_id}/payment", json={"amount": amount})


def release_claim(claim_id: str, reason: str) -> Any:
    return call("POST", f"/claims/{claim_id}/release", json={"reason": reason})


def start_run(max_claims: int) -> Any:
    return call("POST", "/runs", json={"max_claims": max_claims})


def get_current_run() -> Any:
    return call("GET", "/runs/current")


def update_todos(run_id: int, todos: list[dict[str, str]]) -> Any:
    return call("PUT", f"/runs/{run_id}/todos", json={"todos": todos})


def finish_run(run_id: int, summary: str) -> Any:
    return call("POST", f"/runs/{run_id}/finish", json={"summary": summary})
