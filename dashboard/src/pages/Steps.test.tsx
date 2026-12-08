import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { Step } from "../api";
import { stubApi } from "../../test/stubApi";
import { Steps } from "./Steps";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const PATH = "/api/claims/CLM-1003/steps";

function step(number: number, title: string, detail: string): Step {
  return { number, title, detail, at: "2026-12-08T16:43:31+00:00" };
}

const HELD = "A payout over $1,000.00 needs a handler's sign-off.";

it("lists the agent's steps in order, with what the system answered", async () => {
  stubApi({
    [PATH]: [
      step(1, "Read claim CLM-1003", ""),
      step(2, "Approve for $3,750.00", "Approved for $3,750.00."),
      step(3, "Pay $3,750.00", HELD),
    ],
  });
  render(<Steps claimId="CLM-1003" />);
  expect(await screen.findByText(HELD)).toBeDefined();
  const items = screen.getAllByRole("listitem");
  expect(items.map((item) => item.textContent.slice(0, 1))).toEqual([
    "1",
    "2",
    "3",
  ]);
  expect(items[0]?.textContent).toContain("Read claim CLM-1003");
  expect(items[1]?.textContent).toContain("Approved for $3,750.00.");
  expect(items[2]?.textContent).toContain("Pay $3,750.00");
  expect(screen.queryByText("No steps yet.")).toBeNull();
});

it("says when the agent has not started", async () => {
  stubApi({ [PATH]: [] });
  render(<Steps claimId="CLM-1003" />);
  expect(await screen.findByText("No steps yet.")).toBeDefined();
  expect(screen.queryAllByRole("listitem")).toHaveLength(0);
});

it("shows each new step within a second", async () => {
  vi.useFakeTimers();
  const routes = { [PATH]: [step(1, "Read claim CLM-1003", "")] };
  stubApi(routes);
  render(<Steps claimId="CLM-1003" />);
  await act(() => vi.advanceTimersByTimeAsync(0));
  expect(screen.getAllByRole("listitem")).toHaveLength(1);
  routes[PATH] = [...routes[PATH], step(2, "Read policy POL-2003", "")];
  await act(() => vi.advanceTimersByTimeAsync(1000));
  expect(screen.getAllByRole("listitem")).toHaveLength(2);
  expect(screen.getByText("Read policy POL-2003")).toBeDefined();
});

it("says when the steps cannot be read", async () => {
  stubApi({});
  render(<Steps claimId="CLM-1003" />);
  expect(await screen.findByText(`No answer for ${PATH}`)).toBeDefined();
});
