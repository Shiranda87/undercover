# Status

The pilot is being built from `docs/PLAN.md`. Phase 1 of 6 is done.

## What's built

- `backend/`: a SQLite database built from `data/`, and the operations that read it: the claims queue, a claim in full, a policy with its plan's limits, a customer's claim history, the handlers and the policy wording
- `agent/`: still the skeleton, an entry point `run(claim_id, thread_id)` with one tool that calls the health route
- `dashboard/`: still the skeleton, one page that shows whether the backend is up
- `e2e/`: one test of that page

## How to run it

- `uv sync` and `npm install` install everything
- `npm run dev` starts the backend on port 8000 and the dashboard on port 5173. The backend builds its database the first time it starts
- `uv run -m backend.seed` rebuilds the database from `data/`, so every claim is waiting again
- `npm run check` runs every check

The database is `backend/undercover.db`, or the file named in `UNDERCOVER_DB`.
