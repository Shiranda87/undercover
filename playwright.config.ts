import { defineConfig } from "@playwright/test";

// The tests run on their own ports with a freshly seeded database of their
// own, so they never change the claims in `npm run dev`.
const BACKEND = "http://127.0.0.1:8001";
const DASHBOARD = "http://localhost:5174";

export default defineConfig({
  testDir: "e2e",
  outputDir: "e2e/test-results",
  reporter: "list",
  use: { baseURL: DASHBOARD },
  webServer: [
    {
      command:
        "uv run -m backend.seed && uv run -m uvicorn backend.main:app --port 8001",
      url: `${BACKEND}/api/health`,
      env: { UNDERCOVER_DB: "backend/e2e.db" },
      reuseExistingServer: false,
    },
    {
      command: "npx vite dashboard --port 5174 --strictPort",
      url: DASHBOARD,
      env: { BACKEND_URL: BACKEND },
      reuseExistingServer: false,
    },
  ],
});
