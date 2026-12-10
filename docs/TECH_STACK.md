# Tech stack

- `backend/`: FastAPI and SQLite. The claims manual and the policy wording are stored by numbered section, found by table of contents or word search. Every API operation has an `operation_id`, a one-line docstring and no optional inputs. Paying a claim is a separate operation that takes the amount.
- `agent/`: two agents built with LangChain's `create_agent` on OpenRouter, and no other agent framework. The queue agent plans a run as a to-do list and hands each claim to a fresh claim agent through a `work_claim` tool. The claim agent's entry point takes a claim id and a thread id. Both reach claims, documents and their instructions only through the backend's API, and each tool is named after the backend operation it calls, apart from `work_claim`. LangChain middleware retries provider errors and caps model calls, and a middleware of our own checks for missed claims. The harness code enforces the cap and the retry rules rather than the model. The agents use `deepseek/deepseek-v4.1-flash` with low reasoning effort by default, or the model in the environment variable `MODEL_NAME` if set, such as `openrouter/free`.
- `dashboard/`: React, Vite and TypeScript.
- `e2e/`: Playwright tests.
- `data/`: the business data the backend starts from. The agent never sees `data/evals/`, which holds the answer key.

Python 3.12 with uv, all in the root `pyproject.toml`. Node 26. The OpenRouter key is `OPENROUTER_API_KEY` in `.env`.
