# Process

`uv sync` and `npm install` at the repo root install everything, including a git pre-commit hook. `npm run dev` starts the backend and the dashboard.

`npm run check` runs every check:

- Python: ruff (lint and format), pyright, and pytest with 80% coverage
- TypeScript: ESLint, Prettier, tsc, and vitest with 80% coverage
- Playwright end-to-end tests

The pre-commit hook runs the format, lint, type and unit test checks on every commit.

## Planning

When asked to plan, as in "Please plan the pilot", write the plan to `docs/PLAN.md` and write no code.

- Start with the design: the modules the work touches or adds, what each one owns, and which way the imports run. Say where the existing structure no longer fits, and restructure it in the first phase rather than working around it. Check the framework's documentation for its own way of doing what the plan needs.
- Split the work into phases, usually 5 or 6, each building on the last.
- Give each phase detailed success criteria that you can verify yourself: tests that pass, commands and their output, API calls and their responses, and pages you check in the browser with the Playwright MCP server. Write each one as a checkbox.
- Then stop and wait until you are asked to implement the plan.

## Implementing

When asked to implement the plan, as in "Please implement the plan for the pilot", build every phase in order without stopping. For each phase:

1. Build it, with tests.
2. Check every success criterion and fix whatever fails.
3. Have a fresh subagent review the phase's diff (`git diff`). It must not be the agent that wrote the code: give it `docs/CODE_STANDARDS.md`, the design in the plan and the diff, and ask it to review as a strict senior engineer deciding whether to approve a pull request. Fix everything it would block on, and have a fresh subagent review again if the fixes were large. Passing checks are not a review. The reviewer looks in particular for:
   - URLs, paths or calls to another service outside its client module (`grep -rnE "[\"'\`]/api" agent dashboard/src backend` should find only the base URL in each client module and the prefix in `backend/main.py`, apart from tests)
   - a second way of doing something the code already does
   - a module importing a helper from a module that doesn't own it
   - a module that has grown past one concern, or a function that has grown past one job
   - code the framework already provides
   - agent instructions that read as a script of steps rather than a goal
   - a change to the database schema: run the app against the database as it was before the change, not only a fresh one, and tell the student to reseed in the report
4. Tick off its criteria in `docs/PLAN.md` and update `docs/STATUS.md`.
5. Commit. The pre-commit hook runs the checks; if it fails, fix the problem and commit again.

When the last phase is done, have a fresh subagent review the whole change since the plan started in the same way, run `npm run check` and report the results, with what the review found and fixed.

## Rules

- Add tests with each change. Tests never call a model; use a stub model.
- Where a structural rule can be checked by a test, write one, as `agent/tests/test_structure.py` does for the agent's modules.
- Outside a plan, commit each change once you have checked it.
- Run `npm run check` before you hand work over.
- Never use `git commit --no-verify`.
- Never lower a threshold, turn off a rule or exclude a file to get a green run. If a rule looks wrong, stop and ask.
- Keep `docs/STATUS.md` up to date.
- Never push.
- Don't open `data/evals/` unless you're asked to.
- Everything must work on Windows: write `package.json` scripts as `uv run` commands or `.mjs` files.
