# Status

The pilot is being built from `docs/PLAN.md`. Phases 1 to 5 of 6 are done: the backend, the UnderCover Agent and the dashboard. The last phase runs the whole pilot with the real model.

## What's built

- `backend/`: a SQLite database built from `data/`, and the API in `docs/PLAN.md`. It reads the claims queue, a claim in full, a policy with its plan's limits, a customer's claim history, the handlers, the policy wording and the agent's instructions. It works a claim: start, record a step, approve, decline, refer, pay, sign off and requeue
- The payment rule: a payout over the limit in `data/company.json` ($1,000) is held as waiting for sign-off, the backend refuses to pay it, and a handler's sign-off pays it
- `agent/`: the UnderCover Agent. `run(claim_id, thread_id)` works one claim with seven tools that call the API, and records each step. Its instructions are `backend/instructions.md`, and it is given the policy wording with them. A run that ends before the claim is finished puts the claim back in the queue
- `dashboard/`: the queue, with a count for each state and a row for each claim, refreshed every two seconds; a claim in full, with its policy, the customer's earlier claims, the agent's decision and the agent's steps, which arrive as the agent works; the control a handler uses to sign off a held payout, which pays it; and the agent's instructions, read only. It follows `docs/BRAND.md` in light and dark mode
- `e2e/`: tests of the queue, a claim's steps arriving, a held payout signed off, and the instructions. They run on ports 8001 and 5174 with a database of their own, `backend/e2e.db`, so they never change the claims in `npm run dev`

## How to run it

- `uv sync` and `npm install` install everything
- `npm run dev` starts the backend on port 8000 and the dashboard on port 5173. The backend builds its database the first time it starts
- `uv run -m agent` works every waiting claim in queue order, and `uv run -m agent CLM-1001` works one claim. The backend must be running
- `uv run -m backend.seed` rebuilds the database from `data/`, so every claim is waiting again. A decided claim is final, so this is how to run the queue again
- `npm run check` runs every check

The agent uses `openai/gpt-6-luna`, which needs credit on the OpenRouter account. Set `MODEL_NAME=openrouter/free` in `.env` to use a free model instead.

The database is `backend/undercover.db`, or the file named in `UNDERCOVER_DB`.
