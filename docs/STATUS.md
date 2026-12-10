# Status

The claims pilot in `docs/PLAN.md` is built: all six phases are done.

The agent's harness in `docs/PLAN_HARNESS.md` is in progress: phases 1 to 5 are done. The backend serves the claims manual and the policy wording by section (`list_sections`, `read_section`, `search_documents`), and `release_claim` puts a claim that failed before its decision back in the queue, or leaves it for a handler (`needs_handler`) after its second failure. A run of the queue (`start_run`, `get_current_run`, `update_todos`, `finish_run`) holds its cap, its to-do list and its summary, and starting one releases any claim an earlier run left in progress. `get_instructions` returns two sets, `queue` and `claim`, from `backend/instructions_queue.md` and `backend/instructions_claim.md`, without the policy wording.

The claim agent now looks up the manual and the wording with `list_sections`, `read_section` and `search_documents`, and records each section it reads as a `source` step. It runs on `deepseek/deepseek-v4.1-flash` with low reasoning effort unless `MODEL_NAME` is set, retries provider errors and stops after 40 model calls. `work_claim` wraps it: a claim that fails before its decision is released, and an approval within the limit that wasn't paid is paid once. `uv run -m agent CLM-1001` goes through `work_claim`.

The queue agent (`agent/queue_agent.py`) runs the queue: `uv run -m agent` works every waiting claim and `uv run -m agent --max 5` at most five. It writes the run's to-do list with `update_todos`, hands each claim to `work_claim`, and finishes with `finish_run`. The cap is enforced in code, a failed claim is tried again after the others, and a middleware check sends the agent back to work if it stops with claims still to work.

The dashboard shows the current run on the queue page, with its to-do list and summary, refreshing every two seconds, and a fifth state, Left for a handler. A claim page lists "What the agent read" and shows `source` steps as Read and `error` steps as Failed. The instructions page shows the two sets.

## Running it

- `npm run dev` starts the backend on port 8000 and the dashboard on http://localhost:5173.
- `uv run -m backend.seed` rebuilds the database from `data/`, putting every claim back in the queue.
- `uv run -m agent` runs the queue agent over every waiting claim, `uv run -m agent --max 5` caps the run at five claims, and `uv run -m agent CLM-1001` works one claim. Each prints one line per claim, and a queue run ends with its summary. All use the real model through OpenRouter.

## Built

- `backend/`: SQLite database seeded from `data/` (never `data/evals/`), at `undercover.db` or the path in `UNDERCOVER_DB`, created on startup when missing. Read operations: `health`, `list_claims`, `get_claim`, `get_policy`, `get_claim_history`, `list_handlers`, `list_steps`, `get_instructions`. Workflow operations: `start_claim`, `record_step`, `record_decision`, `pay_claim`, `sign_off_claim`. A claim moves from waiting to in progress to decided, or to waiting for sign-off when an approval pays over the limit in `company.json`. `pay_claim` refuses such a payout with a 403 until a handler signs off, and signing off pays it. The agent's instructions are in `backend/instructions.md`, and `get_instructions` serves them followed by the policy wording. A test checks that every operation follows the API rules.
- `agent/`: `run(claim_id, thread_id)` starts the claim, fetches its instructions from the backend and works the claim with five tools named after backend operations: `get_claim`, `get_policy`, `get_claim_history`, `record_decision` and `pay_claim`. It records every tool call, tool result and message as a step. `work_queue()` runs it on each waiting claim, and reports a failed claim and moves on.
- `dashboard/`: the queue (`/`), with counts by state and a line per claim. A claim in full (`/claims/:claimId`), with its policy, earlier claims, the decision and payment, the agent's steps as it works, and a sign-off form for a held payout. The agent's instructions (`/instructions`), read only. The queue and a claim page refresh every two seconds. Styled to `BRAND.md` in light and dark mode.
- `e2e/`: tests of the three pages, the agent's steps appearing on a claim page, and a handler signing off a held payout. Playwright runs its own backend on port 8001 with `e2e/undercover.db`, and its own dashboard on port 5174, so it can run next to `npm run dev`.

## Last live run

On September 27, 2026, `uv run -m agent` with `openai/gpt-6-luna` worked all 25 claims in 2 minutes 47 seconds: 17 approve, 5 decline and 3 refer. Three approvals were over $1,000 and waited for sign-off (CLM-1003, CLM-1008 and CLM-1011), and every other approval was paid its payout. These decisions have not yet been scored against the handlers' decisions in `data/evals/`.
