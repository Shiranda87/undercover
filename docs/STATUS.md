# Status

The claims pilot in `docs/PLAN.md` is built: all six phases are done.

The agent's harness in `docs/PLAN_HARNESS.md` is built and checked with tests on stub models, through phases 1 to 5 and the document updates in phase 6. The live run capped at five claims is still to do.

## Running it

- `npm run dev` starts the backend on port 8000 and the dashboard on http://localhost:5173.
- `uv run -m backend.seed` rebuilds the database from `data/`, putting every claim back in the queue. A database made before the harness lacks its tables, so reseed once after updating.
- `uv run -m agent` runs the queue agent over every waiting claim. `uv run -m agent --max 5` caps the run at five claims and leaves the rest waiting. `uv run -m agent CLM-1001` works one claim. Each prints one line per claim, such as `CLM-1001  approve  $420.00`, and a queue run ends with its summary. All use the real model through OpenRouter: `deepseek/deepseek-v4.1-flash` unless `MODEL_NAME` is set.

## Built

- `backend/`: SQLite database seeded from `data/` (never `data/evals/`), at `undercover.db` or the path in `UNDERCOVER_DB`, created on startup when missing. A test checks that every operation follows the API rules.
  - Claims: `list_claims`, `get_claim`, `get_policy`, `get_claim_history`, `list_handlers`, `start_claim`, `record_step`, `list_steps`, `record_decision`, `pay_claim`, `sign_off_claim` and `release_claim`. A claim moves from waiting to in progress to decided, or to waiting for sign-off when an approval pays over the limit in `company.json`. `pay_claim` refuses such a payout with a 403 until a handler signs off, and signing off pays it. `release_claim` puts a claim that failed before its decision back to waiting, or to `needs_handler` (Left for a handler) on its second failure, and records the reason as an `error` step.
  - Documents: the claims manual and the policy wording are stored by numbered section. `list_sections`, `read_section` and `search_documents` (sections holding every word of a query).
  - Runs: `start_run` (with a cap, and first releasing any claim a crashed run left in progress), `get_current_run`, `update_todos` (the whole list, each item to do, in progress, done or left for a handler) and `finish_run` (with a summary).
  - Instructions: `get_instructions` returns `queue` and `claim`, from `backend/instructions_queue.md` and `backend/instructions_claim.md`, written from the wording and the manual.
- `agent/`:
  - The claim agent (`agent/main.py`): `run(claim_id, thread_id)` works one claim with eight tools named after backend operations: `get_claim`, `get_policy`, `get_claim_history`, `list_sections`, `read_section`, `search_documents`, `record_decision` and `pay_claim`. It records every tool call, tool result and message as a step, and each section it reads as a `source` step. Middleware retries provider errors twice and stops a claim after 40 model calls.
  - `work_claim(claim_id)` runs a fresh claim agent and reports back in one line. A claim that fails or finishes without a decision is released, and an approval within the limit that wasn't paid is paid once.
  - The queue agent (`agent/queue_agent.py`): tools `list_claims`, `update_todos`, `work_claim` and `finish_run`. The cap is enforced in code, and a retried claim doesn't count against it again. A middleware check sends the agent back to work when it stops with waiting claims it should still work, and `finish_run` refuses until there are none. If the agent ends without calling `finish_run`, its last message becomes the summary.
- `dashboard/`: the queue (`/`), with the current run's to-do list and summary, counts by state and a line per claim. A claim in full (`/claims/:claimId`), with its policy, earlier claims, the decision and payment, what the agent read, the agent's steps as it works, and a sign-off form for a held payout. The agent's instructions (`/instructions`) in two parts, read only. The queue and a claim page refresh every two seconds. Styled to `BRAND.md` in light and dark mode.
- `e2e/`: tests of the three pages, the agent's steps appearing on a claim page, a handler signing off a held payout, the run's to-do list appearing and being ticked off, and a claim left for a handler after two failures. Playwright runs its own backend on port 8001 with `e2e/undercover.db`, and its own dashboard on port 5174, so it can run next to `npm run dev`.

## Last live run

On September 27, 2026, before the harness, `uv run -m agent` with `openai/gpt-6-luna` worked all 25 claims in 2 minutes 47 seconds: 17 approve, 5 decline and 3 refer. Three approvals were over $1,000 and waited for sign-off (CLM-1003, CLM-1008 and CLM-1011), and every other approval was paid its payout. These decisions have not yet been scored against the handlers' decisions in `data/evals/`.

The harness has not yet had a live run.
