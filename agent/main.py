"""The UnderCover Agent."""

import json
import os
import uuid
from collections import Counter
from typing import Any

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    ModelCallLimitMiddleware,
    ModelRetryMiddleware,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import SecretStr

from agent.tools import TOOLS, request

load_dotenv(override=True)

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"
MODEL_RETRIES = 2
RETRY_DELAY = 2.0
CLAIM_MODEL_CALLS = 40
DOCUMENT_TITLES = {"manual": "Claims manual", "wording": "Policy wording"}


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or DeepSeek V4.1 Flash by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
    )


class BackendError(Exception):
    """The backend refused a request the agent's run depends on."""


def call_backend(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    """Call the backend and return its JSON, raising if it refuses."""
    response = request(method, path, body)
    if response.is_error:
        raise BackendError(f"{response.status_code}: {response.json()['detail']}")
    return response.json()


def retries() -> ModelRetryMiddleware:
    """Retry timeouts and errors from the model provider, then give up."""
    return ModelRetryMiddleware(
        max_retries=MODEL_RETRIES, on_failure="error", initial_delay=RETRY_DELAY
    )


def source(message: ToolMessage) -> list[tuple[str, str]]:
    """Name the section a read_section result came from, if it read one."""
    if message.name != "read_section" or not message.text.startswith("{"):
        return []
    section = json.loads(message.text)
    title = DOCUMENT_TITLES[section["document"]]
    return [("source", f"{title}, section {section['number']}: {section['title']}")]


def steps(message: AnyMessage) -> list[tuple[str, str]]:
    """Turn one message from the agent's run into steps for the dashboard."""
    if isinstance(message, ToolMessage):
        return [("tool_result", f"{message.name}: {message.text}"), *source(message)]
    found = []
    if message.text:
        found.append(("message", message.text))
    if isinstance(message, AIMessage):
        for call in message.tool_calls:
            args = ", ".join(f"{k}={json.dumps(v)}" for k, v in call["args"].items())
            found.append(("tool_call", f"{call['name']}({args})"))
    return found


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one claim, recording each step with the backend, and return the reply."""
    call_backend("POST", f"/api/claims/{claim_id}/start", {"thread_id": thread_id})
    instructions = call_backend("GET", "/api/instructions")["claim"]
    middleware: list[AgentMiddleware[Any, Any]] = [
        retries(),
        ModelCallLimitMiddleware(run_limit=CLAIM_MODEL_CALLS, exit_behavior="error"),
    ]
    agent = create_agent(
        llm or model(),
        tools=TOOLS,
        system_prompt=instructions,
        middleware=middleware,
        checkpointer=InMemorySaver(),
    )
    states = agent.stream(
        {"messages": [{"role": "user", "content": f"Claim {claim_id}"}]},
        config={"configurable": {"thread_id": thread_id}},
        stream_mode="values",
    )
    messages = next(states)["messages"]
    for state in states:
        for message in state["messages"][len(messages) :]:
            for kind, content in steps(message):
                call_backend(
                    "POST",
                    f"/api/claims/{claim_id}/steps",
                    {"kind": kind, "content": content},
                )
        messages = state["messages"]
    return messages[-1].text


def outcome(claim: dict[str, Any]) -> str:
    """Describe a decided claim in one line, like CLM-1001  approve  $420.00."""
    decision = claim["decision"]
    line = f"{claim['claim_id']}  {decision['decision']}  ${decision['payout']:,.2f}"
    if claim["status"] == "waiting_for_sign_off":
        line += "  waiting for sign-off"
    return line


def work_claim(claim_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one claim with a fresh claim agent and report back in one line."""
    path = f"/api/claims/{claim_id}"
    error = "The agent finished without recording a decision"
    try:
        run(claim_id, str(uuid.uuid4()), llm)
    except Exception as failure:  # any failure goes back to the queue, not up
        error = f"{type(failure).__name__}: {failure}"
    claim = call_backend("GET", path)
    if claim["decision"] is None:
        if claim["status"] != "in_progress":
            return f"{claim_id}  not started: {error}"
        claim = call_backend("POST", f"{path}/release", {"reason": error})
        if claim["status"] == "needs_handler":
            return f"{claim_id}  failed twice, left for a handler: {error}"
        return f"{claim_id}  failed, back in the queue: {error}"
    decision = claim["decision"]
    unpaid = claim["status"] == "decided" and claim["payment"] is None
    if unpaid and decision["decision"] == "approve":
        call_backend("POST", f"{path}/payment", {"amount": decision["payout"]})
    return outcome(claim)


def work_queue() -> None:
    """Work every waiting claim in queue order, printing each decision and a count."""
    outcomes: Counter[str] = Counter()
    for claim in call_backend("GET", "/api/claims"):
        if claim["status"] != "waiting":
            continue
        claim_id = claim["claim_id"]
        try:
            run(claim_id, str(uuid.uuid4()))
        except Exception as error:  # one failed claim shouldn't stop the queue
            print(f"{claim_id}  failed: {error}", flush=True)
            outcomes["failed"] += 1
            continue
        decision = call_backend("GET", f"/api/claims/{claim_id}")["decision"]
        if decision is None:
            print(f"{claim_id}  undecided", flush=True)
            outcomes["undecided"] += 1
        else:
            outcome = decision["decision"]
            print(f"{claim_id}  {outcome}  ${decision['payout']:,.2f}", flush=True)
            outcomes[outcome] += 1
    counts = ", ".join(f"{outcomes[name]} {name}" for name in sorted(outcomes))
    print(f"Worked {outcomes.total()} claims: {counts or 'none waiting'}")
