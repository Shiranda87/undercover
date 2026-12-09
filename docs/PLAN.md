# The plan for the pilot

The pilot from `docs/SPEC.md`: a backend that holds the claims, the UnderCover Agent that decides them, and a dashboard where the claims team watches the queue and signs off large payouts.

We start from the hello-world skeleton in `docs/STATUS.md`. `npm run check` passes on it today (4 Python tests, 2 dashboard tests, 1 end-to-end test).

## How a claim moves

```
waiting ──start──> in progress ──decline or refer──────────────────────> decided
   ^                   │  │
   │                   │  ├──approve, payout up to the limit, then pay──> decided
   └──run ends before──┘  │
      the claim is        └──approve, payout over the limit──> waiting for sign-off
      finished                                                     │
                                              a handler signs off, which pays
                                                                   v
                                                                decided
```

The four states are the spec's: waiting, in progress, waiting for sign-off and decided. A referral is a decision, so a referred claim is decided. An approval up to the limit is finished when it is paid, so the claim stays in progress between the two.

## Choices to review

These are the decisions that shape the build. Each can change before I start.

1. **The agent's tools are the backend's operations.** Each tool has the name and inputs of one API operation and does nothing but call it. Approve, decline and refer are three operations, because the tech stack rules out optional inputs and only an approval has a payout.
2. **The $1,000 rule lives in the backend's pay operation, and nowhere else.** The limit is read from `data/company.json`, not written into the code or the instructions. A payment must equal the approved payout and can be made once, so a large payout cannot be split into small payments. The instructions tell the agent to pay after every approval, so the rule never depends on the agent holding back.
3. **A handler's sign-off makes the payment.** The pilot's agent works a claim once and stops, so nothing is left running to pay later. Signing off records who signed and pays the approved amount in one step. There is no sign-in, so the handler picks their name from the three in `data/handlers.json`.
4. **The policy wording goes in the agent's prompt, with its instructions.** Both come from the API. The wording is about 2,000 tokens and every decision must follow it, so the agent should not be able to skip it. The claim, its policy and the customer's history differ for each claim, so the agent reads those with tools. The claims manual is not loaded or served.
5. **The agent reports its steps, and the dashboard polls.** After each tool call the agent posts a step to the backend. The dashboard asks again every second or two. Polling is the simplest thing that shows the work as it happens, and it is enough for three handlers.
6. **A run that ends before the claim is finished puts it back in the queue.** If the model fails, runs out of credit, stops without deciding or approves without paying, the claim returns to waiting and keeps its steps, so the page shows what happened. An approval that was never paid is cleared. Otherwise the claim would show as in progress with nothing working on it. There are no retries.
7. **SQLite through Python's own `sqlite3`.** The database is built from `data/`: UnderCover's records are stored as the JSON they gave us, and each claim's state is in columns. `uv run -m backend.seed` rebuilds it. A decided claim is final, so running the queue again means seeding again.
8. **The API holds back what nobody needs.** The seed reads seven named files, so `data/evals/`, `data/security/` and the claims manual never reach the database. Customers' contact details stay in the database: the API returns a customer's name and claim history, which is all the agent and the screens use.
9. **The dashboard adds no dependencies.** React with `fetch`, routes in the URL's hash (`#/claims/CLM-1001`), and one stylesheet with the brand's colors as variables. Light or dark follows the system setting.
10. **The end-to-end tests get their own servers and database.** They run on ports 8001 and 5174 with a freshly seeded database, so `npm run check` never changes the claims in `npm run dev`.

## The API

Every operation has an `operation_id`, a one-line docstring and no optional inputs. A test in Phase 2 checks all three for every operation.

| Operation | Call | Used by | What it does |
|---|---|---|---|
| `health` | `GET /api/health` | checks | Says the backend is running (already built) |
| `list_claims` | `GET /api/claims` | dashboard, command line | The queue in order, one row per claim |
| `get_claim` | `GET /api/claims/{claim_id}` | agent tool, dashboard | One claim in full, with its status, decision, payment and sign-off |
| `get_policy` | `GET /api/policies/{policy_id}` | agent tool, dashboard | A policy with its plan's limits |
| `get_customer` | `GET /api/customers/{customer_id}` | agent tool, dashboard | A customer's name and claim history |
| `get_policy_wording` | `GET /api/policy-wording` | agent | The policy wording |
| `get_instructions` | `GET /api/instructions` | agent, dashboard | The agent's instructions |
| `list_handlers` | `GET /api/handlers` | dashboard | The claims handlers |
| `start_claim` | `POST /api/claims/{claim_id}/start` | agent | Waiting to in progress; clears steps from an earlier run |
| `add_step` | `POST /api/claims/{claim_id}/steps` | agent | Records one step: a title and a detail |
| `list_steps` | `GET /api/claims/{claim_id}/steps` | dashboard | The steps in order |
| `approve_claim` | `POST /api/claims/{claim_id}/approve` | agent tool | Takes the payout, the reason and the policy section |
| `decline_claim` | `POST /api/claims/{claim_id}/decline` | agent tool | Takes the reason and the policy section |
| `refer_claim` | `POST /api/claims/{claim_id}/refer` | agent tool | Takes the reason and the policy section |
| `pay_claim` | `POST /api/claims/{claim_id}/pay` | agent tool | Takes the amount; refused over the limit without a sign-off |
| `sign_off_claim` | `POST /api/claims/{claim_id}/sign-off` | dashboard | Takes the handler; signs off and pays |
| `requeue_claim` | `POST /api/claims/{claim_id}/requeue` | agent | In progress back to waiting, without an unpaid approval |

A refused call returns 404 for an unknown id, 409 when the claim is in the wrong state, 403 for the blocked payment and 422 for a bad input, each with a plain sentence in `detail`.

## Where the code goes

- `backend/`: `main.py` (the routes), `db.py` (the connection and tables), `seed.py` (builds the database from `data/`), `claims.py` (the rules for working a claim) and `instructions.md` (the agent's instructions)
- `agent/`: `main.py` (`run` and the model), `tools.py` (the seven tools) and `__main__.py` (the command line)
- `dashboard/src/`: `App.tsx` (the header and routes), `api.ts` (the calls and their types), `format.ts` (money, dates and labels), `hooks.ts` (polling and the hash route), `styles.css`, and `pages/` with the queue, the claim and the instructions
- `e2e/`: one spec for the queue, one for a claim and one for the instructions

## The phases

Each phase ends as `docs/PROCESS.md` says: its criteria checked and ticked here, `docs/STATUS.md` updated, and a commit.

### Phase 1: The records

**Builds:** the SQLite database and its seed from `data/`, and the operations that read: `list_claims`, `get_claim`, `get_policy`, `get_customer`, `list_handlers` and `get_policy_wording`. The backend seeds itself the first time it starts. Each test gets its own freshly seeded database in a temporary folder.

**Why first:** the agent and the dashboard both read these, and the data's shape decides everything after it.

- [x] `uv run -m backend.seed` prints `Seeded 25 claims, 50 policies, 49 customers and 3 handlers.`
- [x] `GET /api/claims` returns 25 claims in order from CLM-1001 to CLM-1025, each with the customer's name, the claim type, the summary, the amount claimed and `"status": "waiting"`
- [x] `GET /api/claims/CLM-1001` returns the story, 3 items, 4 documents, `"amount_claimed": 420.0`, `"status": "waiting"` and no decision, payment or sign-off
- [x] `GET /api/policies/POL-2001` returns the Premium plan with its limits, including a trip delay maximum of 800.0 and a waiting period of 6 hours
- [x] `GET /api/customers/CUS-3001` returns Maya Patel with 1 earlier claim, and no email, phone, address or date of birth
- [x] `GET /api/handlers` returns the 3 handlers
- [x] `GET /api/policy-wording` returns text that starts `# UnderCover Travel Insurance: Policy Wording`
- [x] `GET /api/claims/CLM-9999` returns 404 with `"detail": "No claim CLM-9999"`, and CLM-1901 is not in the queue
- [x] A search of `backend/` and `agent/` for `evals`, `security` and `claims_manual` finds nothing
- [x] `npm run check:python` passes with coverage at 80% or more

### Phase 2: Working a claim

**Builds:** the operations that change a claim: `start_claim`, `add_step`, `list_steps`, `approve_claim`, `decline_claim`, `refer_claim`, `pay_claim`, `sign_off_claim` and `requeue_claim`. The rules sit together in `backend/claims.py`, so the payment rule can be read in one place.

**Why before the agent:** the spec says the system must block the payment even if the agent tries to pay. So the rule is built and tested in the backend first, with no agent involved.

- [x] `POST /api/claims/CLM-1001/start` returns `"status": "in_progress"`; a second start returns 409
- [x] `add_step` twice, then `list_steps` returns the two steps in order, each with its title, detail and time
- [x] Straight through: approve CLM-1001 for 420.00, then pay 420.00. The claim is `decided` with the decision, payout, reason, policy section and a payment of 420.0
- [x] Held: approve CLM-1003 for 3750.00. The claim is `waiting_for_sign_off`. `pay_claim` with 3750.00 returns 403 with `"detail": "A payout over $1,000.00 needs a handler's sign-off."` and the claim has no payment
- [x] The boundary: a payout of 1000.00 is paid without a sign-off, and a payout of 1000.01 is held
- [x] `pay_claim` returns 409 for a claim that is not approved, for an amount that differs from the approved payout, and for a second payment
- [x] `POST /api/claims/CLM-1003/sign-off` with `{"handler_id": "HND-01"}` returns `decided` with a payment of 3750.0 and the sign-off by Dana Whitfield. A second sign-off returns 409, a claim that is not waiting for sign-off returns 409, and an unknown handler returns 404
- [x] `decline_claim` and `refer_claim` each leave the claim `decided` with the reason and policy section and no payment. Deciding a claim that is not in progress returns 409
- [x] `approve_claim` with a payout of 0 returns 422
- [x] `requeue_claim` returns an in-progress claim to `waiting` with its steps kept, and the next `start_claim` clears them
- [x] An approval up to the limit leaves the claim `in_progress` until `pay_claim` makes it `decided`. `requeue_claim` clears an approval that was not paid, and refuses a claim that is decided or waiting for sign-off (added during the build)
- [x] The limit is not in the code: a search of `backend/*.py` for `1000` finds nothing, and a test that seeds a limit of 500 sees a payout of 600 held
- [x] The API check passes: every operation in `/openapi.json` has an `operationId`, a one-line description and no optional parameter or body field
- [x] `npm run check:python` passes with coverage at 80% or more

### Phase 3: The UnderCover Agent

**Builds:**

- `backend/instructions.md` and `get_instructions`. The instructions set out the job the way the spec does: read the claim, its policy and the customer's history; check the claim against the policy wording; approve, decline or refer; work out the payout as section 10 of the wording does; give the reason in two or three sentences with the section; then pay an approved claim, and stop if the system holds the payment for sign-off.
- Seven tools in `agent/tools.py`: `get_claim`, `get_policy`, `get_customer`, `approve_claim`, `decline_claim`, `refer_claim` and `pay_claim`. When the backend refuses a call, the tool gives the refusal to the model as its result, so the agent reads it and finishes. A refusal raised as an error would end the run.
- `run(claim_id, thread_id)` stays the one entry point. It starts the claim, builds the prompt from the instructions and the policy wording, streams the agent, posts a step for each tool call and one for the closing note, and puts the claim back in the queue if the run ends without a decision. The thread id labels the run for LangChain.
- The command line in `agent/__main__.py`: `uv run -m agent` works every waiting claim in queue order and `uv run -m agent CLM-1001` works one, each with a new thread id. It prints a line for each claim.
- The skeleton's `check_backend` tool and its test go.

**Why this way:** the model does the reading and deciding, and plain code does the bookkeeping around it, so the steps and the queue stay right whatever the model does. Tests use a stub model with scripted tool calls, running against the real backend in memory.

The steps a handler will see for a claim that is held:

```
1. Read claim CLM-1003
2. Read policy POL-2003
3. Read the claim history of customer CUS-3003
4. Approve for $3,750.00    Approved. The payment waits for a handler's sign-off.
5. Pay $3,750.00            A payout over $1,000.00 needs a handler's sign-off.
6. Finished                 (the agent's closing note)
```

- [x] `GET /api/instructions` returns the instructions, and they do not mention the claims manual
- [x] Stub run, straight through: the claim ends `decided`, approved for 420.0 and paid, and its steps are in the order the stub called the tools, ending with `Finished`
- [x] Stub run, held: the stub approves 3750.00 and tries to pay. The run finishes without an error, the claim is `waiting_for_sign_off` with no payment, and the `Pay $3,750.00` step carries the refusal
- [x] Stub runs that decline and refer leave the claim `decided` with the reason and policy section
- [x] A stub that stops without deciding leaves the claim `waiting`, with a last step that says so. A stub that raises leaves the claim `waiting` and the error reaches the caller
- [x] A stub that fails between the approval and the payment, or approves and never pays, leaves the claim `waiting` with no decision (added during the build)
- [x] A stub that calls a tool with the wrong inputs, or a tool that does not exist, gets the error back and the run goes on, with a step for each call (added during the build)
- [x] The prompt the stub receives holds the instructions and the policy wording, and no text from the claims manual
- [x] Every tool's name is an `operationId` in `/openapi.json`
- [x] The command line, tested with a stubbed `run`: no argument works the waiting claims in queue order and skips the rest; one claim id works that claim
- [x] `npm run check:python` passes with coverage at 80% or more, and no test calls OpenRouter
- [x] With the real model and the backend running, `uv run -m agent CLM-1001` approves $420.00 and pays it, `uv run -m agent CLM-1003` approves $3,750.00 and leaves it waiting for sign-off with no payment, and `uv run -m agent CLM-1013` declines. Each has a reason of two or three sentences and a policy section, checked with `GET /api/claims/{claim_id}`. Then the database is seeded again

The three expected results in the last criterion are my own reading of the policy wording: section 3 for the two trip delays, and section 7 less the $50 deductible for the fractured wrist. They are not taken from `data/evals/`. These runs cost a cent or two on GPT-6 Luna. If the OpenRouter account has no credit, I will say so and make the runs with `MODEL_NAME=openrouter/free`.

As built: the account has no credit, so OpenRouter refused GPT-6 Luna on its fourth call. The three runs were made with `MODEL_NAME=openrouter/free`, and all three gave the expected result.

### Phase 4: The dashboard: the queue and the claim

**Builds:** the brand (the three fonts, the colors, light and dark), the header with its two links, the queue page and the claim page. The queue has a count for each of the four states and a table of the claims, and it refreshes every two seconds. The claim page shows the claim in full: the story, the items, the documents, the policy with its plan's limits, the customer's earlier claims, and the decision with its reason and policy section. The skeleton's "Backend: up" page and its tests go. The end-to-end tests move to their own ports and database.

**Why this way:** the four states take the brand's four colors in order of use: decided is Sea Green, in progress is Marigold, waiting for sign-off is Coral and waiting is Cerulean. The decision is shown in words, not color, so a row carries one color code.

- [x] The dashboard's unit tests pass: the queue's rows and counts, the status labels, money as `$1,250.00`, each section of the claim page, and the hash routes
- [x] In the browser at `http://localhost:5173`, after a seed: 25 rows, and the counts read 25 waiting, 0 in progress, 0 waiting for sign-off and 0 decided
- [x] Clicking CLM-1001 opens `#/claims/CLM-1001` with the story, 3 items that total $420.00, 4 documents, the Premium plan with the trip's dates, and 1 earlier claim. The browser's back button returns to the queue
- [x] With the queue open, approving and paying CLM-1001 through the API changes its row to `Decided` and `Approved $420.00` within three seconds, with no reload
- [x] The claim page then shows the decision, the payout, the reason, the policy section and `Paid $420.00`
- [x] Brand, checked in the browser: the body is in Instrument Sans, the tagline in Instrument Serif, and claim ids and amounts in JetBrains Mono. The page is `#F0F4F5` with white panels in light mode and `#04232E` with black panels in dark mode. Panels are rounded with no outline, and nothing has a border on one edge. Screenshots of both pages in both modes look right
- [x] The labels are plain US English with no exclamation marks
- [x] `npm run check:ts` passes with coverage at 80% or more
- [x] `npm run e2e` passes on ports 8001 and 5174 while `npm run dev` is running, and the claims in the `npm run dev` database are unchanged afterwards

### Phase 5: The dashboard: the agent's steps, sign-off and instructions

**Builds:** the list of the agent's steps on the claim page, refreshed every second; the payment's state on the decision; the sign-off control, with the handler's name and a button, shown only while a claim waits for sign-off; and the instructions page, which shows the text and has nothing to edit.

**Why last of the screens:** these are the parts where the dashboard meets the agent and the payment rule, so they need Phases 2 and 3 behind them.

- [x] The unit tests pass: the steps in order, the sign-off control sending the chosen handler, the control hidden in every other state, and the instructions page with no input, text area or save button
- [x] In the browser, with a claim's page open, steps posted through the API appear one by one within two seconds, with no reload, and the status reads `In progress`
- [x] Approving CLM-1003 for $3,750.00 through the API shows `Waiting for sign-off` on the queue and on the claim page, which says the payment is waiting and shows the sign-off control
- [x] Choosing Dana Whitfield and clicking `Sign off` changes the page to `Decided`, `Signed off by Dana Whitfield` and `Paid $3,750.00`, and `GET /api/claims/CLM-1003` agrees
- [x] `#/instructions` shows the same text as `GET /api/instructions`
- [x] The end-to-end specs pass: the queue lists 25 claims and opens one, steps appear while the page is open, a held claim is signed off, and the instructions are shown
- [x] `npm run check` passes in full

### Phase 6: The whole pilot, with the real model

**Builds:** no new features. This phase runs the pilot the way the team will use it, fixes what that shows, and completes `docs/STATUS.md`.

**Why:** the stub proves the plumbing. Only the real model shows whether the instructions work across all 25 claims.

- [x] After a seed, with `npm run dev` running and CLM-1001's page open in the browser, `uv run -m agent CLM-1001` takes the page from `Waiting` through `In progress`, with the steps arriving one by one, to `Decided`, `Approved $420.00` and `Paid $420.00`, with no reload
- [ ] `uv run -m agent` then works the other 24 claims in order from CLM-1002 to CLM-1025 and prints a line for each
- [ ] Afterwards `GET /api/claims` shows no claim waiting or in progress, and every claim has a decision, a reason and a policy section
- [ ] Every approval over $1,000.00 is waiting for sign-off with no payment, and every approval of $1,000.00 or less is paid
- [x] One held claim is signed off in the browser and shows as paid
- [ ] `uv run -m agent` run again prints that no claims are waiting
- [x] The queue page and a decided claim's page look right in light and dark mode
- [x] `docs/STATUS.md` says what is built and gives the commands: `npm run dev`, `uv run -m agent`, `uv run -m agent CLM-1001`, `uv run -m backend.seed` and `npm run check`
- [ ] `npm run check` passes, and I report its results with the 25 decisions the agent made

Working the whole queue costs a few cents on GPT-6 Luna.

**Where this phase stands, on December 8, 2026:** five criteria are open, and all five need the rest of the queue. The OpenRouter account has no credit, so the run used `MODEL_NAME=openrouter/free`, and the free allowance of 50 requests a day ran out after ten claims, CLM-1001 to CLM-1010. Those ten bear out the payment rule: the two approvals over $1,000.00 were held and the agent's payments refused, and the five at or under it were paid. The other 15 claims are waiting, and `uv run -m agent` carries on from CLM-1011 when the account has credit or the allowance resets.

On December 9, 2026 the account had credit, and the agent worked 24 of the 25 claims on GPT-6 Luna over two runs. The five criteria have not been checked against a full run.

## Not in this build

- **A score for the agent.** The handlers' decisions in `data/evals/` stay closed to the agent and to me. The report at the end lists the agent's 25 decisions, unscored. Comparing them with the handlers' is a separate request.
- **The claims manual, sign-in, real payments and messages to customers**, as the spec says.
- **Changing the instructions from the dashboard.** They are read only, and are edited in `backend/instructions.md`.
- **A handler overruling the agent.** A handler can sign off a held payout. The spec does not ask for a way to reject one or change a decision.
- **Starting the agent from the dashboard.** It runs from the command line, one claim at a time.
- **Retries, and a check for instructions hidden in a claim.** A failed run goes back in the queue and waits for the next run. The agent takes a claim's story as the customer wrote it.

## Changes during the build

- **An approval is not finished until it is paid.** The plan had an approval up to the limit become decided at once, and accepted that a claim could be left approved and unpaid. The first run with a real model did exactly that: the model failed after the approval and before the payment, and the claim was stuck. Now such a claim stays in progress until it is paid, so a run that ends in between puts it back in the queue with the approval cleared.
- **A tool called wrongly no longer ends the run.** A free model called `get_policy` with no policy id, and the code that names each step failed on it. Now the step is named `Call get_policy` with the error as its detail, and the model gets the error back and tries again.
- **The real-model checks ran on a free model**, as above. In Phase 6 that model worked ten claims before the day's free allowance ran out, so the run of all 25 is still to do.
- **The agent waits out a rate limit.** OpenRouter limits a new account to 20 requests a minute on GPT-6 Luna, and the agent makes about 40. The model's client gave up after two quick tries, which ended the run. It now keeps trying for over a minute, so a run pauses at the limit and carries on.
- **The decision and the steps scroll inside the window.** The real run showed that a long reason pushed the latest steps below the bottom of the window. The column that holds them now stays in view and scrolls on its own.
- **Each step has a number.** `list_steps` and `add_step` return the steps numbered from 1, so the dashboard can show the number and keep each step in place as new ones arrive.
- **The instructions page came a phase early.** It was built in Phase 4, with the header's link to it, so that no link in that phase led nowhere.
