import { defineConfig } from "@playwright/test";

// The tests run their own backend and dashboard, on their own ports and
// database, so they never touch the servers started by `npm run dev`.
export default defineConfig({
  testDir: "e2e",
  outputDir: "e2e/test-results",
  reporter: "list",
  use: { baseURL: "http://localhost:5174" },
  // Starting a run releases every claim left in progress, so the run tests go
  // after the tests that work on single claims.
  projects: [
    { name: "claims", testIgnore: "run.spec.ts" },
    { name: "runs", testMatch: "run.spec.ts", dependencies: ["claims"] },
  ],
  webServer: [
    {
      command:
        "uv run -m backend.seed && uv run -m uvicorn backend.main:app --port 8001",
      url: "http://127.0.0.1:8001/api/health",
      env: { UNDERCOVER_DB: "e2e/undercover.db" },
    },
    {
      command: "npx vite dashboard --port 5174 --strictPort",
      url: "http://localhost:5174",
      env: { UNDERCOVER_API: "http://127.0.0.1:8001" },
    },
  ],
});
