import { act, cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { row } from "../../test/records";
import { stubApi } from "../../test/stubApi";
import { Queue } from "./Queue";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const QUEUE = [
  row({ claim_id: "CLM-1001" }),
  row({ claim_id: "CLM-1002", status: "in_progress" }),
  row({
    claim_id: "CLM-1003",
    status: "waiting_for_sign_off",
    decision: "approve",
    payout: 3750,
  }),
  row({ claim_id: "CLM-1004", status: "decided", decision: "decline" }),
  row({ claim_id: "CLM-1005", status: "decided", decision: "refer" }),
];

function count(label: string): string | null {
  const tile = screen.getByText(label, { selector: ".count-label" });
  return within(tile.closest("li") as HTMLElement).getByText(/^\d+$/)
    .textContent;
}

it("lists the claims in order with a link to each", async () => {
  stubApi({ "/api/claims": QUEUE });
  render(<Queue />);
  const links = await screen.findAllByRole("link");
  expect(links.map((link) => link.textContent)).toEqual(
    QUEUE.map((claim) => claim.claim_id),
  );
  expect(links[0]?.getAttribute("href")).toBe("#/claims/CLM-1001");
  expect(screen.getAllByText("Maya Patel")).toHaveLength(5);
  expect(screen.getAllByText("Trip delay")).toHaveLength(5);
  expect(screen.getAllByText("$420.00")).toHaveLength(5);
});

it("counts the claims in each state", async () => {
  stubApi({ "/api/claims": QUEUE });
  render(<Queue />);
  await screen.findByText("Claims queue");
  expect(count("Waiting")).toBe("1");
  expect(count("In progress")).toBe("1");
  expect(count("Waiting for sign-off")).toBe("1");
  expect(count("Decided")).toBe("2");
});

it("shows each decision in words", async () => {
  stubApi({ "/api/claims": QUEUE });
  render(<Queue />);
  expect(await screen.findByText("Approved $3,750.00")).toBeDefined();
  expect(screen.getByText("Declined")).toBeDefined();
  expect(screen.getByText("Referred")).toBeDefined();
});

it("refreshes every two seconds", async () => {
  vi.useFakeTimers();
  const routes = { "/api/claims": [row({})] };
  stubApi(routes);
  render(<Queue />);
  await act(() => vi.advanceTimersByTimeAsync(0));
  expect(count("Decided")).toBe("0");
  routes["/api/claims"] = [
    row({ status: "decided", decision: "approve", payout: 420, paid: true }),
  ];
  await act(() => vi.advanceTimersByTimeAsync(2000));
  expect(count("Decided")).toBe("1");
  expect(screen.getByText("Approved $420.00")).toBeDefined();
});

it("says so when the backend does not answer", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
  render(<Queue />);
  expect(await screen.findByText("offline")).toBeDefined();
});
