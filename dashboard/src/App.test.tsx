import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import type { Run } from "./api";
import { Refusal, claim, history, policy, stubApi, summary } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function renderAt(path: string) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

it("shows the queue with counts by state", async () => {
  stubApi({
    "GET /api/claims": [
      summary,
      {
        ...summary,
        claim_id: "CLM-1003",
        status: "decided",
        decision: "approve",
        payout: 420,
      },
    ],
  });
  renderAt("/");
  const link = await screen.findByRole("link", { name: "CLM-1002" });
  expect(link.getAttribute("href")).toBe("/claims/CLM-1002");
  expect(screen.getByLabelText("Waiting: 1")).toBeDefined();
  expect(screen.getByLabelText("Decided: 1")).toBeDefined();
  expect(screen.getByLabelText("In progress: 0")).toBeDefined();
  const row = screen.getByRole("row", { name: /CLM-1003/ });
  expect(within(row).getByText("Approved")).toBeDefined();
  expect(within(row).getByText("$420.00")).toBeDefined();
  expect(screen.getAllByText("$1,150.00")).toHaveLength(2);
  expect(screen.getAllByText("Jul 20, 2026")).toHaveLength(2);
});

it("shows an error when the queue can't load", async () => {
  stubApi({ "GET /api/claims": new Refusal(500, "The backend is down") });
  renderAt("/");
  expect((await screen.findByRole("alert")).textContent).toBe(
    "The backend is down",
  );
});

it("shows a claim in full", async () => {
  stubApi({
    "GET /api/claims/CLM-1002": claim,
    "GET /api/policies/POL-2002": policy,
    "GET /api/customers/CUS-3002/claims": history,
  });
  renderAt("/claims/CLM-1002");
  expect(await screen.findByText(claim.story)).toBeDefined();
  expect(
    screen.getByRole("heading", { name: claim.summary, level: 1 }),
  ).toBeDefined();
  expect(screen.getByText("Wool suit")).toBeDefined();
  const total = screen.getByRole("rowheader", { name: "Total" }).closest("tr");
  expect(total?.textContent).toContain("$1,150.00");
  expect(screen.getByText("One checked bag not delivered.")).toBeDefined();
  expect(screen.getByText("Carrier report")).toBeDefined();
  expect(await screen.findByText("Premium")).toBeDefined();
  expect(screen.getByText("Electronics Plus")).toBeDefined();
  expect(
    screen.getByText("Prague, Czech Republic, Jun 20, 2026 to Jun 30, 2026"),
  ).toBeDefined();
  expect(
    await screen.findByText("Checked bag arrived 30 hours late in Lisbon"),
  ).toBeDefined();
  expect(screen.getByText("Waiting")).toBeDefined();
});

it("shows a policy without add-ons and a customer with no earlier claims", async () => {
  stubApi({
    "GET /api/claims/CLM-1002": claim,
    "GET /api/policies/POL-2002": { ...policy, add_ons: [] },
    "GET /api/customers/CUS-3002/claims": [],
  });
  renderAt("/claims/CLM-1002");
  expect(await screen.findByText("None")).toBeDefined();
  expect(await screen.findByText("No earlier claims")).toBeDefined();
});

it("says when a claim doesn't exist, and stops asking for it", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const fetchMock = stubApi({});
  renderAt("/claims/CLM-9999");
  expect(await screen.findByText("Claim not found")).toBeDefined();
  const asked = fetchMock.mock.calls.map(([path]) => path);
  expect(asked.toSorted((a, b) => a.localeCompare(b))).toEqual([
    "/api/claims/CLM-9999",
    "/api/claims/CLM-9999/steps",
  ]);
  await vi.advanceTimersByTimeAsync(5000);
  expect(fetchMock).toHaveBeenCalledTimes(2);
  vi.useRealTimers();
});

it("shows other errors loading a claim", async () => {
  stubApi({ "GET /api/claims/CLM-1002": new Refusal(500, "Server error") });
  renderAt("/claims/CLM-1002");
  expect((await screen.findByRole("alert")).textContent).toBe("Server error");
});

it("shows the agent's instructions read only", async () => {
  stubApi({
    "GET /api/instructions": { queue: "# The queue", claim: "# A claim" },
  });
  renderAt("/instructions");
  expect(await screen.findByText("# The queue")).toBeDefined();
  expect(screen.getByText("# A claim")).toBeDefined();
  expect(
    screen.getByRole("heading", { name: "Running the queue" }),
  ).toBeDefined();
  expect(
    screen.getByRole("heading", { name: "Working a claim" }),
  ).toBeDefined();
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
});

it("says when a page doesn't exist", () => {
  stubApi({});
  renderAt("/nowhere");
  expect(screen.getByText("Page not found")).toBeDefined();
});

const run: Run = {
  run_id: 1,
  max_claims: 5,
  started_at: "2026-12-10T09:00:00+00:00",
  finished_at: null,
  todos: [
    { content: "CLM-1003: emergency medical", status: "done" },
    { content: "CLM-1001: trip delay", status: "left_for_handler" },
    { content: "CLM-1002: baggage", status: "in_progress" },
    { content: "CLM-1004: passport", status: "to_do" },
  ],
  summary: null,
};

async function runPanel() {
  const heading = await screen.findByRole("heading", { name: "Current run" });
  const panel = heading.closest("section");
  if (!panel) throw new Error("The run heading has no panel");
  return within(panel);
}

it("says when there's no run yet, and shows a claim left for a handler", async () => {
  stubApi({
    "GET /api/claims": [{ ...summary, status: "needs_handler" }],
  });
  renderAt("/");
  expect(await (await runPanel()).findByText(/No run yet/)).toBeDefined();
  expect(screen.getByLabelText("Left for a handler: 1")).toBeDefined();
  const row = screen.getByRole("row", { name: /CLM-1002/ });
  expect(within(row).getByText("Left for a handler")).toBeDefined();
});

it("shows the current run's to-do list", async () => {
  stubApi({ "GET /api/claims": [summary], "GET /api/runs/current": run });
  renderAt("/");
  const panel = await runPanel();
  const items = await panel.findAllByRole("listitem");
  expect(items.map((item) => item.textContent)).toEqual([
    "DoneCLM-1003: emergency medical",
    "Left for a handlerCLM-1001: trip delay",
    "In progressCLM-1002: baggage",
    "To doCLM-1004: passport",
  ]);
  expect(panel.getByText(/capped at 5 claims, running\. 2 of 4/)).toBeDefined();
});

it("shows a finished run with its summary", async () => {
  stubApi({
    "GET /api/claims": [summary],
    "GET /api/runs/current": {
      ...run,
      todos: [],
      finished_at: "2026-12-10T09:05:00+00:00",
      summary: "Nothing needed working.",
    },
  });
  renderAt("/");
  const panel = await runPanel();
  expect(await panel.findByText("Nothing needed working.")).toBeDefined();
  expect(panel.getByText(/hasn't written its to-do list/)).toBeDefined();
  expect(panel.getByText(/finished at/)).toBeDefined();
});

it("shows an error when the run can't load", async () => {
  stubApi({
    "GET /api/claims": [summary],
    "GET /api/runs/current": new Refusal(500, "The run is unreadable"),
  });
  renderAt("/");
  const panel = await runPanel();
  expect((await panel.findByRole("alert")).textContent).toBe(
    "The run is unreadable",
  );
});
