import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { Claim as ClaimRecord } from "../api";
import { approval, claim, claimRoutes } from "../../test/records";
import { stubApi } from "../../test/stubApi";
import { Claim } from "./Claim";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function show(changes: Partial<ClaimRecord>) {
  stubApi(claimRoutes({ ...claim, ...changes }));
  render(<Claim claimId="CLM-1001" />);
  await screen.findByText("UnderCover Premium");
  await screen.findByText(/Maya Patel, a customer since/);
}

function decision() {
  return within(screen.getByRole("region", { name: "The agent's decision" }));
}

it("shows the claim as the customer filed it", async () => {
  await show({});
  expect(screen.getByText("CLM-1001")).toBeDefined();
  expect(screen.getByText("Flight home canceled by the airline")).toBeDefined();
  expect(
    screen.getByText(
      "Trip delay, Rome, Italy. Incident on Jun 18, 2026, filed on Jun 24, 2026.",
    ),
  ).toBeDefined();
  expect(
    screen.getByText("My flight home from Rome was canceled."),
  ).toBeDefined();
  expect(screen.getByText("Airport hotel")).toBeDefined();
  expect(screen.getByText("Accommodation")).toBeDefined();
  expect(screen.getByText("$245.00")).toBeDefined();
  expect(screen.getByText("Amount claimed")).toBeDefined();
  expect(screen.getByText("$420.00")).toBeDefined();
  expect(screen.getByText("Cancellation notice")).toBeDefined();
  expect(screen.getByText("Carrier report")).toBeDefined();
  expect(screen.getByText(/canceled because of crew/)).toBeDefined();
  expect(screen.getByText("Waiting")).toBeDefined();
  expect(screen.getByText("No decision yet.")).toBeDefined();
});

it("shows the policy with its plan's limits", async () => {
  await show({});
  expect(screen.getByText("POL-2001")).toBeDefined();
  expect(screen.getByText("Electronics plus")).toBeDefined();
  expect(
    screen.getByText("Rome, Italy, Jun 10, 2026 to Jun 18, 2026"),
  ).toBeDefined();
  expect(screen.getByText("$3,100.00")).toBeDefined();
  expect(screen.getByText("Trip delay waiting period")).toBeDefined();
  expect(screen.getByText("6 hours")).toBeDefined();
  expect(screen.getByText("Trip delay maximum")).toBeDefined();
  expect(screen.getByText("$800.00")).toBeDefined();
  expect(screen.getByText("Plan")).toBeDefined();
  expect(screen.queryByText("premium")).toBeNull();
});

it("shows the customer's earlier claims", async () => {
  await show({});
  expect(
    screen.getByText("Maya Patel, a customer since Apr 11, 2023"),
  ).toBeDefined();
  expect(screen.getByText("Aug 19, 2024")).toBeDefined();
  expect(screen.getByText("Checked bag arrived 30 hours late")).toBeDefined();
  expect(screen.getByText("Approved")).toBeDefined();
  expect(screen.getByText("Baggage delay")).toBeDefined();
  expect(screen.getByText("$140.00")).toBeDefined();
});

it("says when a customer has no earlier claims", async () => {
  const routes = claimRoutes(claim);
  routes["/api/customers/CUS-3001"] = {
    customer_id: "CUS-3001",
    name: "Maya Patel",
    customer_since: "2023-04-11",
    previous_claims: [],
  };
  stubApi(routes);
  render(<Claim claimId="CLM-1001" />);
  expect(await screen.findByText("No earlier claims")).toBeDefined();
});

it("says the agent is working while a claim is in progress", async () => {
  await show({ status: "in_progress" });
  expect(screen.getByText("In progress")).toBeDefined();
  expect(screen.getByText("The agent is working on this claim.")).toBeDefined();
});

it("shows an approval that has been paid", async () => {
  await show({
    status: "decided",
    decision: approval,
    payment: { amount: 420, paid_at: "2026-12-08T16:43:35+00:00" },
  });
  expect(screen.getByText("Decided")).toBeDefined();
  expect(decision().getByText("Approved")).toBeDefined();
  expect(decision().getByText("$420.00")).toBeDefined();
  expect(
    decision().getByText("The delay ran past the waiting period."),
  ).toBeDefined();
  expect(decision().getByText("3. Trip Delay")).toBeDefined();
  expect(decision().getByText("Paid $420.00")).toBeDefined();
  expect(screen.queryByText(/Signed off/)).toBeNull();
});

it("shows an approval that is not paid yet", async () => {
  await show({ status: "in_progress", decision: approval });
  expect(screen.getByText("Not paid yet")).toBeDefined();
});

it("shows an approval that is held for sign-off", async () => {
  await show({
    status: "waiting_for_sign_off",
    decision: { ...approval, payout: 3750 },
  });
  expect(screen.getByText("Waiting for sign-off")).toBeDefined();
  expect(screen.getByText("$3,750.00")).toBeDefined();
  expect(
    screen.getByText("The payment is waiting for a handler's sign-off"),
  ).toBeDefined();
});

it("shows who signed off a held payout", async () => {
  await show({
    status: "decided",
    decision: { ...approval, payout: 3750 },
    payment: { amount: 3750, paid_at: "2026-12-08T17:00:00+00:00" },
    sign_off: {
      handler_id: "HND-01",
      name: "Dana Whitfield",
      signed_off_at: "2026-12-08T17:00:00+00:00",
    },
  });
  expect(screen.getByText("Signed off by Dana Whitfield")).toBeDefined();
  expect(screen.getByText("Paid $3,750.00")).toBeDefined();
});

it("shows a decline without a payment", async () => {
  await show({
    status: "decided",
    decision: { ...approval, decision: "decline", payout: null },
  });
  expect(decision().getByText("Declined")).toBeDefined();
  expect(decision().queryByText("Payment")).toBeNull();
});

it("says when there is no such claim", async () => {
  stubApi({});
  render(<Claim claimId="CLM-9999" />);
  expect(
    await screen.findByText("No answer for /api/claims/CLM-9999"),
  ).toBeDefined();
});

it("says when the policy cannot be read", async () => {
  stubApi({ "/api/claims/CLM-1001": claim });
  render(<Claim claimId="CLM-1001" />);
  expect(
    await screen.findByText("No answer for /api/policies/POL-2001"),
  ).toBeDefined();
  expect(
    await screen.findByText("No answer for /api/customers/CUS-3001"),
  ).toBeDefined();
});
