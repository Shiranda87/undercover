"""The agent harness: builds the agents, records their work and keeps runs safe."""

import json
import os
import uuid
from typing import Any

from dotenv import load_dotenv
from langchain.agents import AgentState, create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    ModelCallLimitMiddleware,
    ModelRetryMiddleware,
    ToolCallRequest,
    ToolErrorMiddleware,
    hook_config,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.runtime import Runtime
from pydantic import SecretStr

from agent import api, undercover
from agent.context import RunContext
from agent.tools import CLAIM_TOOLS, QUEUE_TOOLS

load_dotenv(override=True)

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"
MODEL_RETRIES = 2
RETRY_DELAY = 2.0
CLAIM_MODEL_CALLS = 40
QUEUE_MODEL_CALLS = 200


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or DeepSeek V4.1 Flash by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
    )


def refusal(error: Exception, _: ToolCallRequest) -> str | None:
    """Hand a refusal from the backend back to the model; let anything else fail."""
    return f"Refused: {error}" if isinstance(error, api.ApiError) else None


class CheckForMissedClaims(AgentMiddleware[AgentState, RunContext]):
    """Send the queue agent back to work if it stops with claims still to work."""

    @hook_config(can_jump_to=["model"])
    def after_model(
        self, state: AgentState, runtime: Runtime[RunContext]
    ) -> dict[str, Any] | None:
        """When the agent is about to finish, check the queue for missed claims."""
        last = state["messages"][-1]
        if isinstance(last, AIMessage) and last.tool_calls:
            return None
        missed = runtime.context.missed()
        if not missed:
            return None
        reminder = (
            f"Before you finish: {', '.join(missed)} still need working in this run. "
            "Work them, update the to-do list, then call finish_run."
        )
        return {"messages": [HumanMessage(content=reminder)], "jump_to": "model"}


Middleware = AgentMiddleware[Any, Any, Any]


def middleware(model_calls: int, *extra: Middleware) -> list[Middleware]:
    """Retry provider errors, return refusals to the model and cap model calls."""
    return [
        ModelRetryMiddleware(
            max_retries=MODEL_RETRIES, on_failure="error", initial_delay=RETRY_DELAY
        ),
        ToolErrorMiddleware(on_error=refusal),
        *extra,
        ModelCallLimitMiddleware(run_limit=model_calls, exit_behavior="end"),
    ]


def steps(message: AnyMessage) -> list[tuple[str, str]]:
    """Turn one message from a claim agent into steps for the dashboard."""
    found: list[tuple[str, str]] = []
    if isinstance(message, ToolMessage):
        found.append(("tool_result", f"{message.name}: {message.text}"))
        if message.name == "read_section" and message.status == "success":
            found.append(("source", undercover.source(json.loads(message.text))))
        return found
    if message.text:
        found.append(("message", str(message.text)))
    if isinstance(message, AIMessage):
        for call in message.tool_calls:
            args = ", ".join(f"{k}={json.dumps(v)}" for k, v in call["args"].items())
            found.append(("tool_call", f"{call['name']}({args})"))
    return found


def run_claim(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one claim with a fresh claim agent, recording each step as it happens."""
    api.start_claim(claim_id, thread_id)
    agent = create_agent(
        llm or model(),
        tools=CLAIM_TOOLS,
        system_prompt=api.get_instructions()["claim"],
        middleware=middleware(CLAIM_MODEL_CALLS),
    )
    task = {"role": "user", "content": f"Claim {claim_id}"}
    seen = 1
    messages: list[AnyMessage] = []
    for state in agent.stream({"messages": [task]}, stream_mode="values"):
        messages = state["messages"]
        for message in messages[seen:]:
            for kind, content in steps(message):
                api.record_step(claim_id, kind, content)
        seen = len(messages)
    return messages[-1].text


def work_claim(claim_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one claim as a subagent, and report back in one line whatever happens."""
    error = "The agent finished without recording a decision"
    try:
        run_claim(claim_id, str(uuid.uuid4()), llm)
    except Exception as failure:  # any failure is settled, never passed up
        error = f"{type(failure).__name__}: {failure}"
    return undercover.settle(claim_id, error)


def run_queue(
    max_claims: int | None = None,
    llm: BaseChatModel | None = None,
    claim_llm: BaseChatModel | None = None,
) -> None:
    """Run the queue agent over the waiting claims, up to max_claims of them."""
    waiting = [c for c in api.list_claims() if c["status"] == "waiting"]
    if not waiting:
        print("No claims are waiting.")
        return

    def work(claim_id: str) -> str:
        line = work_claim(claim_id, claim_llm)
        print(line, flush=True)
        return line

    run = api.start_run(max_claims or len(waiting))
    context = RunContext(run["run_id"], run["max_claims"], work)
    agent = create_agent(
        llm or model(),
        tools=QUEUE_TOOLS,
        system_prompt=api.get_instructions()["queue"],
        middleware=middleware(QUEUE_MODEL_CALLS, CheckForMissedClaims()),
        context_schema=RunContext,
    )
    task = f"Work the queue. This run may work at most {context.max_claims} claims."
    result = agent.invoke({"messages": [HumanMessage(content=task)]}, context=context)
    run = api.get_current_run()
    if run["finished_at"] is None:
        summary = result["messages"][-1].text or "The run ended early."
        run = api.finish_run(context.run_id, summary)
    print(f"Worked {len(context.tried)} claims. {run['summary']}")
