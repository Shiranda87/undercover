# Plan: the agent's harness

This plan builds the brief in `docs/HARNESS.md` on top of the finished pilot (`docs/PLAN.md`, `docs/STATUS.md`), in six phases. Each phase leaves `npm run check` green and is committed before the next one starts.

When it's done, one run of the UnderCover Agent works the whole queue. A queue agent plans the run as a to-do list, which the queue page shows, and hands each claim to a fresh claim agent that reports back in one line. The claim agent looks up the sections of the claims manual and the policy wording it needs, and the claim page shows what it read. A failed claim goes back in the queue once, then is left for a handler. Nothing is decided or paid twice. A run can be capped at a number of claims.

## Design

### Why this shape

The pilot's code did the organizing: a Python loop fed the agent one claim at a time, with the whole policy wording in the prompt. The brief asks the agent to organize its own work, so the work splits between two agents built with LangChain's `create_agent`, the framework we already use:

- The **queue agent** sees the waiting claims, writes the to-do list, chooses the order, hands out claims and writes the summary. Its context stays small: one line back per claim.
- The **claim agent** is the pilot's agent with new tools. It starts with a clean context for each claim, so a long run doesn't get more expensive with each step.

Some things are too important to leave to a model, so the **harness**, the code around the agents, does them every time: the cap, retries, putting a failed claim back in the queue, the check for missed claims, and the rules the backend already enforces. The model chooses what to do, and the code makes sure the result is safe. We add no new framework. `deepagents` is already in `pyproject.toml` for the labs, but the brief asks us not to use another agent framework in the product, so we build these pieces ourselves.

### Claim states

One new state, for a claim that failed twice:

| State | Meaning | Label on screen | Color |
| --- | --- | --- | --- |
| `waiting` | In the queue, not started | Waiting | Cerulean |
| `in_progress` | The agent is working on it | In progress | Marigold |
| `waiting_for_sign_off` | Approved over $1,000, payment held | Waiting for sign-off | Coral |
| `decided` | Decided, and paid if approved within the limit | Decided | Sea Green |
| `needs_handler` | Failed twice before a decision | Left for a handler | Raspberry |

Each claim gets an `attempts` count, which starts at 0. Reseeding resets it.

### Backend changes

The database gains a `documents` table with one row per numbered section of `claims_manual.md` and `policy_wording.md`, split on `## ` headings when the database is seeded. It also gains a `runs` table: id, cap, start and finish times, the to-do list as JSON, and the summary. The policy wording leaves `settings`.

| Operation | Route | What it does |
| --- | --- | --- |
| `list_sections` | `GET /api/documents/{document}/sections` | `document` is `manual` or `wording`. The section numbers and titles, like a table of contents |
| `read_section` | `GET /api/documents/{document}/sections/{number}` | One section in full |
| `search_documents` | `GET /api/documents/search?query=...` | The sections of both documents that contain every word of the query, each with its matching lines |
| `release_claim` | `POST /api/claims/{claim_id}/release` | Body `{reason}`. A claim in progress with no decision goes back to `waiting`, or to `needs_handler` if this was its second failure. Records the reason as an `error` step. 409 if the claim isn't in progress or already has a decision |
| `start_run` | `POST /api/runs` | Body `{max_claims}`. Starts a run with an empty to-do list. First it releases any claim left in progress with no decision by an earlier run that crashed, counting it as a failed attempt |
| `get_current_run` | `GET /api/runs/current` | The latest run, with its to-do list and summary. 404 before the first run |
| `update_todos` | `PUT /api/runs/{run_id}/todos` | Body `{todos}`: the whole list, each item `{content, status}` with status `to_do`, `in_progress`, `done` or `left_for_handler` |
| `finish_run` | `POST /api/runs/{run_id}/finish` | Body `{summary}`. 409 if the run has already finished |
| `get_instructions` | `GET /api/instructions` | Now `{queue, claim}`: the two sets of instructions, without the wording appended |

The search finds sections by matching words, with no embeddings. With two short documents, a handler would use the table of contents and a word search, so the agent does the same. Steps gain two kinds: `source` (a section the agent read) and `error` (why an attempt failed). The rules that stop anything being decided or paid twice are already in the backend: `start_claim` needs a waiting claim, `record_decision` needs a claim in progress, and `pay_claim` pays once.

### The claim agent

- Tools: `get_claim`, `get_policy`, `get_claim_history`, `list_sections`, `read_section`, `search_documents`, `record_decision` and `pay_claim`. Each is still named after the backend operation it calls.
- Instructions in `backend/instructions_claim.md`, written from the policy wording and the claims manual. They give the order of work from manual section 4, then tell the agent to look up the sections it needs instead of relying on memory. For example, the benefit's section of the wording, section 10 for the payout, the manual's document table, repeat claims, meals without receipts and the interpretation notes. They name no claim and use no handler decision.
- `run(claim_id, thread_id)` works as before, and records a `source` step for each `read_section` call, like "Claims manual, section 9: Repeat claims".
- Middleware: LangChain's `ModelRetryMiddleware` retries timeouts and provider errors, and `ModelCallLimitMiddleware` stops a claim that loops. A run it stops counts as a failure.
- The model: `deepseek/deepseek-v4.1-flash` with low reasoning effort, unless `MODEL_NAME` is set.

### Working one claim safely: `work_claim`

`work_claim(claim_id)` in `agent/main.py` wraps `run()` with a new thread id and returns one line:

- On success, the decision and payout: `CLM-1001  approve  $420.00`.
- If `run()` raises before a decision, it calls `release_claim` with the error and returns `CLM-1001  failed, back in the queue: <error>` or `CLM-1001  failed twice, left for a handler: <error>`.
- If the claim was decided but the agent didn't finish, the decision stands and is never made again. If it is an approval within the limit with no payment, `work_claim` pays it, and the backend still refuses a second payment or one that needs sign-off.

### The queue agent

- Tools: `list_claims` (the waiting claims, one line each), `update_todos`, `work_claim` and `finish_run`. Only `work_claim` isn't a backend operation: it is the subagent.
- Instructions in `backend/instructions_queue.md`: read the waiting claims, write a to-do list with one item per claim it will work, choose the order and say why, mark each item in progress and then done or left for a handler, then finish with a short summary for the handlers.
- The cap is enforced in code, not by the model. `work_claim` refuses a new claim once the run has started `max_claims` different claims, with a message that says the rest stay waiting. Trying a claim again doesn't count towards the cap.
- **The check for missed claims** is a small `after_model` middleware. When the queue agent is about to finish, it lists the waiting claims. If any were tried in this run (for example, a released claim due its second try), or if the run is under its cap and any are waiting, it adds a message naming them and sends the agent back to work. `ModelCallLimitMiddleware` limits how often this can happen. `finish_run` makes the same check and refuses until nothing is missed.
- `ModelRetryMiddleware` covers this agent too.

### The command line

- `uv run -m agent` works the whole queue, with no cap.
- `uv run -m agent --max 5` works at most five claims, and the rest stay waiting.
- `uv run -m agent CLM-1001` works one claim through `work_claim`, so the same retry and payment rules apply.

The queue run prints each `work_claim` line as it happens, then the summary.

### Dashboard

- **Queue page:** a "Current run" panel above the table, refreshed every two seconds. It shows when the run started, its cap and its to-do list. Each item has a chip: To do, In progress, Done or Left for a handler. The summary appears when the run finishes. Before the first run it says "No run yet". There is also a fifth state tile, Left for a handler.
- **Claim page:** `source` steps show as "Read" with the section, and `error` steps show as "Failed" in Raspberry. A "What the agent read" panel lists the sections read, from the `source` steps.
- **Instructions page:** two sections, "Running the queue" and "Working a claim".

### How the criteria are checked

As in the pilot: API calls against a freshly seeded database (during the build, a scratch backend on port 8010 with its own database, so the dev database isn't reseeded without asking), pages in the browser with the Playwright MCP server, and tests on a stub model. Only the criteria marked "Live" use a real model. Every live run reseeds first and is capped at five claims, as the brief asks. I'll ask before each live run.

## Phase 1: The documents in sections, and failed claims

Seed both documents into sections and add `list_sections`, `read_section` and `search_documents`. Add `attempts`, `release_claim`, the `needs_handler` state and the `source` and `error` step kinds.

- [x] `uv run -m backend.seed` still prints the counts, and pytest checks that the manual has 14 sections and the wording 12
- [x] `curl -s localhost:8000/api/documents/manual/sections` lists 14 sections, the ninth being `Repeat claims`
- [x] `curl -s localhost:8000/api/documents/manual/sections/10` returns "Meals without receipts" with its $35 rule
- [x] `curl -s "localhost:8000/api/documents/search?query=wild%20animals"` returns manual section 7 with the matching lines. An unknown document or section returns 404
- [x] pytest, `release_claim`: the first release moves a claim in progress back to `waiting` with `attempts` 1 and an `error` step. The second, after `start_claim` again, moves it to `needs_handler`. A release on a decided or waiting claim returns 409, and so does `start_claim` on a `needs_handler` claim
- [x] The OpenAPI test passes with the new operations
- [x] `grep -rn evals backend agent dashboard/src` finds nothing
- [x] `npm run check` passes

## Phase 2: Runs and the to-do list

Add the `runs` table and `start_run`, `get_current_run`, `update_todos` and `finish_run`. Split `get_instructions` into `{queue, claim}` with the two new instruction files (the instructions themselves are written in phases 3 and 4). The instructions page shows the two sets now, so the checks stay green.

- [x] pytest: `start_run`, then `update_todos` with three items, then `get_current_run` returns the items in order with their statuses. A status of `maybe` returns 422. `finish_run` stores the summary, and finishing again returns 409
- [x] pytest: `start_run` releases a claim left in progress with no decision, and leaves a decided claim alone
- [x] `curl -s localhost:8000/api/runs/current` returns 404 on a fresh database, and the run after a `POST /api/runs`
- [x] `curl -s localhost:8000/api/instructions` returns `queue` and `claim`, and neither contains the whole policy wording
- [x] `npm run check` passes

## Phase 3: The claim agent

Give the claim agent its new tools, its instructions, `source` steps, middleware and the new default model. Add `work_claim`.

- [x] `backend/instructions_claim.md` is written from the wording and the manual. `grep -rn "CLM-" backend/instructions_*.md` finds nothing
- [x] A pytest test checks that the claim agent's tools are exactly the eight above, each named after a backend operation
- [x] Stub model test: the stub searches for "repeat", reads manual section 9 and wording section 3, then decides and pays. The claim has two `source` steps reading "Claims manual, section 9: Repeat claims" and "Policy wording, section 3: Trip Delay"
- [x] Stub model test: the system prompt is the `claim` instructions from the backend
- [x] Stub model test, failure: a stub that raises before deciding makes `work_claim` return `failed, back in the queue`, and the claim is `waiting` with `attempts` 1. A second failure returns `failed twice, left for a handler`, and the claim is `needs_handler`
- [x] Stub model test: a stub that approves 420.00 within the limit and then raises leaves the claim decided and paid once, with no second decision
- [x] Stub model test: a provider error on the first call is retried by the middleware, and the claim is decided
- [x] `test_model_name`: the default is `deepseek/deepseek-v4.1-flash`, and `MODEL_NAME` still overrides it
- [x] `npm run check` passes

## Phase 4: The queue agent

Build the queue agent, its instructions, the cap, the check for missed claims and the new command line.

- [x] `backend/instructions_queue.md` is written, with no claim ids and nothing from `data/evals/`
- [x] Stub model test, a whole run: the queue stub lists three waiting claims, writes three to-dos, works them in the order it chooses (CLM-1003 first), ticks each one off and finishes. The run's to-do list ends with all three `done`, the summary is stored, and each claim has its own thread id and steps
- [x] Stub model test, the cap: with `--max 2` and three waiting claims, a third `work_claim` is refused with a message about the cap. The third claim stays `waiting`, and the missed-claims check doesn't ask for it
- [x] Stub model test, a failure doesn't stop the run: one claim's stub raises, the run carries on to the next claim, and the failed claim is back in the queue
- [x] Stub model test, tried again: the missed-claims check sees the released claim, the queue stub works it again and it is decided. Only two different claims count towards a cap of 2
- [x] Stub model test, failed twice: a claim that fails on both tries ends `needs_handler`, and its to-do is `left_for_handler`
- [x] Stub model test, the check for missed claims: a queue stub that tries to finish with a claim still waiting under its cap is sent back with a message naming it, and `finish_run` refuses until it is worked
- [x] Command line tests: `uv run -m agent --max 5` passes the cap, `uv run -m agent CLM-1001` goes through `work_claim`, and the queue run prints one line per claim and then the summary
- [x] `npm run check` passes

## Phase 5: The dashboard

Add the current run and its to-do list to the queue page, the new state, the `source` and `error` steps, "What the agent read" and the two-part instructions page.

- [x] vitest covers the run panel (no run yet, a run in progress with each to-do status, a finished run with its summary), the Left for a handler tile and chip, `source` and `error` steps, "What the agent read" and the instructions page
- [x] e2e: the test starts a run and writes a to-do list through the API. Without a reload, the queue page shows the items, then one ticked off as Done
- [x] e2e: a released claim shows the Failed step on its page, and its second release shows Left for a handler
- [x] Browser, `/`: the run panel and five state tiles, with chip colors from the design checked with `browser_evaluate`
- [x] Browser, `/instructions`: "Running the queue" and "Working a claim", read only
- [x] Browser: screenshots of the queue page in light and dark mode follow `BRAND.md`, and `browser_console_messages` shows no errors
- [x] `npm run check` passes

## Phase 6: The live run and the documents

Check the whole harness on the real model, then bring the documents up to date.

- [ ] Live: after `uv run -m backend.seed`, with `npm run dev` running and the queue page open, `uv run -m agent --max 5` on the default model works five claims and prints five lines and a summary
- [ ] Live, in the browser: snapshots taken during the run show the to-do list filling in and its items ticked off. Afterwards `curl -s localhost:8000/api/claims` shows exactly five claims worked and twenty still `waiting`, with none `in_progress`
- [ ] Live: each of the five claim pages shows its steps, with at least one "Read" step and the sections in "What the agent read"
- [x] `docs/SPEC.md`: the manual leaves "Not for now", decisions follow the manual as well as the wording, and the new state and the run's to-do list are described
- [x] `docs/TECH_STACK.md`: the two agents, the middleware, the default model and that tools reach documents through the API
- [ ] `docs/STATUS.md`: what's built, `uv run -m agent`, `--max 5` and `CLM-1001`, and the results of the live run
- [ ] `npm run check` passes

## Not in this plan

- Scoring the agent against `data/evals/`, which stays unopened.
- A handler's screen for claims left for a handler. They show in the queue and their steps say why. What a handler then does is for a later brief.
- Starting a run from the dashboard.
- Durable state across restarts. Runs and to-dos live in SQLite, and the agents' own memory is in-process. Supabase and LangGraph persistence are for Week 2 Day 3.
