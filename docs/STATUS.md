# Status

The pilot is built from `docs/PLAN.md`: the backend, the UnderCover Agent and the dashboard, and `npm run check` passes. One part of the plan's last phase is open: the agent has worked 10 of the 25 claims with a real model, not all 25. See "What's left".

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

The agent uses `openai/gpt-6-luna`, which needs credit on the OpenRouter account. Set `MODEL_NAME=openrouter/free` in `.env` to use a free model instead. An account with no credit gets 50 free requests a day, and a claim takes about five.

The database is `backend/undercover.db`, or the file named in `UNDERCOVER_DB`.

## What's left

- The run of the whole queue. On December 8, 2026 the agent worked CLM-1001 to CLM-1010 on `openrouter/free`, and then the day's free allowance ran out. `uv run -m agent` carries on from the first waiting claim. The five open criteria in Phase 6 of `docs/PLAN.md` need that run
- A run on the default model. The pilot has only been run on free models, because the account has no credit. Their decisions are not a fair test of the instructions: of the ten, two look wrong against the policy wording, CLM-1005 and CLM-1007
- If the agent's process is killed outright while it works a claim, the claim stays in progress. `POST /api/claims/{claim_id}/requeue` puts it back in the queue
