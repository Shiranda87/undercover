"""The queue agent: plans a run as a to-do list and hands out each claim."""

from typing import Any, Literal

from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    AgentState,
    ModelCallLimitMiddleware,
    hook_config,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import BaseTool, tool
from langgraph.runtime import Runtime
from pydantic import BaseModel

from agent import main

QUEUE_MODEL_CALLS = 200


class TodoItem(BaseModel):
    content: str
    status: Literal["to_do", "in_progress", "done", "left_for_handler"]


class QueueRun:
    """One run of the queue: its cap, the claims it has tried, and its tools."""

    def __init__(self, max_claims: int, claim_llm: BaseChatModel | None) -> None:
        run = main.call_backend("POST", "/api/runs", {"max_claims": max_claims})
        self.run_id: int = run["run_id"]
        self.max_claims = max_claims
        self.claim_llm = claim_llm
        self.tried: set[str] = set()
        self.lines: list[str] = []
        self.finished = False

    def waiting(self) -> list[dict[str, Any]]:
        """Return the claims waiting in the queue."""
        claims = main.call_backend("GET", "/api/claims")
        return [claim for claim in claims if claim["status"] == "waiting"]

    def missed(self) -> list[str]:
        """Return the waiting claims this run should still work, within its cap."""
        under_cap = len(self.tried) < self.max_claims
        return [
            claim["claim_id"]
            for claim in self.waiting()
            if claim["claim_id"] in self.tried or under_cap
        ]

    def tools(self) -> list[BaseTool]:
        """Build the queue agent's tools for this run."""

        @tool
        def list_claims() -> str:
            """List the claims waiting in the queue, one line each."""
            lines = [
                f"{c['claim_id']}  {c['claim_type']}  ${c['amount_claimed']:,.2f}"
                f"  submitted {c['submitted_on']}  {c['summary']}"
                for c in self.waiting()
            ]
            room = self.max_claims - len(self.tried)
            return "\n".join(
                [*lines, f"This run may start {room} more claims."]
                if lines
                else ["No claims are waiting."]
            )

        @tool
        def update_todos(todos: list[TodoItem]) -> str:
            """Replace the run's to-do list with the whole list as it now stands."""
            body = {"todos": [todo.model_dump() for todo in todos]}
            main.call_backend("PUT", f"/api/runs/{self.run_id}/todos", body)
            return f"The to-do list has {len(todos)} items."

        @tool
        def work_claim(claim_id: str) -> str:
            """Hand one claim to a fresh claim agent, and get back one line."""
            if claim_id not in self.tried and len(self.tried) >= self.max_claims:
                return (
                    f"Refused: this run is capped at {self.max_claims} claims, "
                    "so the rest stay waiting."
                )
            self.tried.add(claim_id)
            line = main.work_claim(claim_id, self.claim_llm)
            self.lines.append(line)
            print(line, flush=True)
            return line

        @tool
        def finish_run(summary: str) -> str:
            """Finish the run with a short summary for the handlers."""
            missed = self.missed()
            if missed:
                return f"Refused: these claims are still to work: {', '.join(missed)}"
            self.finish(summary)
            return "The run is finished."

        return [list_claims, update_todos, work_claim, finish_run]

    def finish(self, summary: str) -> None:
        """Record the run's summary, once."""
        main.call_backend(
            "POST", f"/api/runs/{self.run_id}/finish", {"summary": summary}
        )
        self.finished = True


class CheckForMissedClaims(AgentMiddleware):
    """Send the queue agent back to work if it stops with claims still to work."""

    def __init__(self, queue_run: QueueRun) -> None:
        super().__init__()
        self.queue_run = queue_run

    @hook_config(can_jump_to=["model"])
    def after_model(
        self, state: AgentState, runtime: Runtime[None]
    ) -> dict[str, Any] | None:
        """When the agent is about to finish, check the queue for missed claims."""
        last = state["messages"][-1]
        if isinstance(last, AIMessage) and last.tool_calls:
            return None
        missed = self.queue_run.missed()
        if not missed:
            return None
        reminder = (
            f"Before you finish: {', '.join(missed)} still need working in this run. "
            "Work them, update the to-do list, then call finish_run."
        )
        return {"messages": [HumanMessage(content=reminder)], "jump_to": "model"}


def work_queue(
    max_claims: int | None = None,
    llm: BaseChatModel | None = None,
    claim_llm: BaseChatModel | None = None,
) -> None:
    """Run the queue agent over the waiting claims, up to max_claims of them."""
    waiting = main.call_backend("GET", "/api/claims")
    count = sum(claim["status"] == "waiting" for claim in waiting)
    if count == 0:
        print("No claims are waiting.")
        return
    queue_run = QueueRun(max_claims or count, claim_llm)
    instructions = main.call_backend("GET", "/api/instructions")["queue"]
    middleware: list[AgentMiddleware[Any, Any]] = [
        main.retries(),
        CheckForMissedClaims(queue_run),
        ModelCallLimitMiddleware(run_limit=QUEUE_MODEL_CALLS, exit_behavior="end"),
    ]
    agent = create_agent(
        llm or main.model(),
        tools=queue_run.tools(),
        system_prompt=instructions,
        middleware=middleware,
    )
    task = f"Work the queue. This run may work at most {queue_run.max_claims} claims."
    result = agent.invoke({"messages": [{"role": "user", "content": task}]})
    if not queue_run.finished:
        queue_run.finish(result["messages"][-1].text or "The run ended early.")
    summary = main.call_backend("GET", "/api/runs/current")["summary"]
    print(f"Worked {len(queue_run.tried)} claims. {summary}")
