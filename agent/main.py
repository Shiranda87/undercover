"""The UnderCover Agent."""

import os
from collections.abc import Iterator

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, ToolCall, ToolMessage
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from agent import tools

load_dotenv(override=True)

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-6-luna"
# OpenRouter limits requests by the minute. The client waits up to 8 seconds
# between tries, so this many tries last longer than one minute.
RETRIES = 14
STEPS = {
    "get_claim": "Read claim {claim_id}",
    "get_policy": "Read policy {policy_id}",
    "get_customer": "Read the claim history of customer {customer_id}",
    "approve_claim": "Approve for ${payout:,.2f}",
    "decline_claim": "Decline",
    "refer_claim": "Refer to a handler",
    "pay_claim": "Pay ${amount:,.2f}",
}
ACTIONS = {"approve_claim", "decline_claim", "refer_claim", "pay_claim"}


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or GPT-6 Luna by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
        max_retries=RETRIES,
    )


def prompt() -> str:
    """Return the agent's instructions, followed by the policy wording."""
    instructions = tools.call("GET", "/api/instructions")["text"]
    wording = tools.call("GET", "/api/policy-wording")["text"]
    return f"{instructions}\n\n{wording}"


def add_step(claim_id: str, title: str, detail: str) -> None:
    """Record one step of the work, for the dashboard to show."""
    step = {"title": title, "detail": detail}
    tools.call("POST", f"/api/claims/{claim_id}/steps", step)


def messages(claim_id: str, thread_id: str, llm: BaseChatModel) -> Iterator[AnyMessage]:
    """Let the agent work the claim, and yield each message as it arrives."""
    agent = create_agent(llm, tools=tools.TOOLS, system_prompt=prompt())
    request = {"role": "user", "content": f"Please decide claim {claim_id}."}
    stream = agent.stream(
        {"messages": [request]},
        config={"configurable": {"thread_id": thread_id}},
        stream_mode="updates",
    )
    for update in stream:
        for node in update.values():
            yield from node["messages"]


def title(call: ToolCall) -> str:
    """Name a step after the tool called, with the id or amount it was given."""
    try:
        return STEPS[call["name"]].format(**call["args"])
    except (KeyError, ValueError):
        return f"Call {call['name']}"


def work(claim_id: str, thread_id: str, llm: BaseChatModel) -> str:
    """Work the claim, recording a step for each tool the agent calls."""
    calls: dict[str | None, ToolCall] = {}
    reply = ""
    for message in messages(claim_id, thread_id, llm):
        if isinstance(message, AIMessage):
            reply = message.text
            calls.update({call["id"]: call for call in message.tool_calls})
        elif isinstance(message, ToolMessage):
            call = calls[message.tool_call_id]
            failed = message.status == "error"
            detail = message.text if call["name"] in ACTIONS or failed else ""
            add_step(claim_id, title(call), detail)
    return reply


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Run the agent on one claim and return its final reply."""
    tools.call("POST", f"/api/claims/{claim_id}/start")
    try:
        reply = work(claim_id, thread_id, llm or model())
        add_step(claim_id, "Finished", reply)
    finally:
        claim = tools.call("GET", f"/api/claims/{claim_id}")
        if claim["status"] == "in_progress":
            back = "The agent did not finish this claim, so it is back in the queue."
            add_step(claim_id, "Stopped early", back)
            tools.call("POST", f"/api/claims/{claim_id}/requeue")
    return reply
