# Code standards

1. Keep it simple, do not overcomplicate.
2. Comments only when necessary.
3. Be concise: a short README and no emojis.
4. IMPORTANT: avoid overly defensive code. Handle exceptions only when necessary.
5. Use uv: ALWAYS `uv run`, NEVER `python3`.
6. TypeScript: strict mode, never `any`.
7. One module per concern, with imports running one way. A module never reaches into another for a helper that belongs elsewhere.
8. Each outside service has one client module: the base URL is defined once, every call goes through it, and there is one way to make a call. No URL or path strings anywhere else. In the agent that is `agent/api.py`, and in the dashboard `dashboard/src/api.ts`.
9. Before extending code, check that its structure still fits the new work. Restructure first rather than adding a second way of doing the same thing.
10. Use the framework's own way of doing a thing before writing one: FastAPI routers for groups of routes, and LangChain's `context_schema` with `ToolRuntime` and its middleware for agents, not closures or classes that build tools.
11. Agents: the harness (building agents, middleware, run loops, recording steps), the tools, and UnderCover's business rules live in separate modules, with all tools in one place.
12. Agent instructions give the agent a goal, what a good result looks like, the rules it must keep and what it has to work with. They are not a numbered script of steps: if the steps are fixed, they belong in code.
