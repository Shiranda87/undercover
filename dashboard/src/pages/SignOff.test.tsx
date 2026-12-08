import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { Claim as ClaimRecord, Status } from "../api";
import { approval, claim, claimRoutes } from "../../test/records";
import { stubApi } from "../../test/stubApi";
import { Claim } from "./Claim";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const HANDLERS = [
  {
    handler_id: "HND-01",
    name: "Dana Whitfield",
    role: "Senior Claims Handler",
    can_approve_over_limit: true,
  },
  {
    handler_id: "HND-02",
    name: "Marcus Oyelaran",
    role: "Claims Handler",
    can_approve_over_limit: true,
  },
  {
    handler_id: "HND-03",
    name: "Priya Raman",
    role: "Claims Handler",
    can_approve_over_limit: false,
  },
];
const SIGN_OFF = "/api/claims/CLM-1001/sign-off";
const held: ClaimRecord = {
  ...claim,
  status: "waiting_for_sign_off",
  decision: { ...approval, payout: 3750 },
};
const signed: ClaimRecord = {
  ...held,
  status: "decided",
  payment: { amount: 3750, paid_at: "2026-12-08T17:00:00+00:00" },
  sign_off: {
    handler_id: "HND-02",
    name: "Marcus Oyelaran",
    signed_off_at: "2026-12-08T17:00:00+00:00",
  },
};

async function show(shown: ClaimRecord, routes: Record<string, unknown>) {
  const calls = stubApi(routes);
  render(<Claim claimId="CLM-1001" />);
  await screen.findByText(shown.story);
  return calls;
}

it("offers the handlers who may sign off, and waits for a name", async () => {
  await show(held, { ...claimRoutes(held), "/api/handlers": HANDLERS });
  await screen.findByRole("option", { name: "Dana Whitfield" });
  const names = screen
    .getAllByRole("option")
    .map((option) => option.textContent);
  expect(names).toEqual([
    "Choose your name",
    "Dana Whitfield",
    "Marcus Oyelaran",
  ]);
  const button = screen.getByRole<HTMLButtonElement>("button", {
    name: "Sign off",
  });
  expect(button.disabled).toBe(true);
});

it("sends the chosen handler and shows the payment", async () => {
  const routes: Record<string, unknown> = {
    ...claimRoutes(held),
    "/api/handlers": HANDLERS,
    [SIGN_OFF]: signed,
  };
  const calls = await show(held, routes);
  await screen.findByRole("option", { name: "Marcus Oyelaran" });
  fireEvent.change(screen.getByLabelText("Signing off as"), {
    target: { value: "HND-02" },
  });
  routes["/api/claims/CLM-1001"] = signed;
  fireEvent.click(screen.getByRole("button", { name: "Sign off" }));
  expect(
    await screen.findByText("Signed off by Marcus Oyelaran"),
  ).toBeDefined();
  expect(screen.getByText("Paid $3,750.00")).toBeDefined();
  expect(screen.queryByRole("button", { name: "Sign off" })).toBeNull();
  const sent = calls.find((call) => call.path === SIGN_OFF);
  expect(sent?.body).toEqual({ handler_id: "HND-02" });
});

it("says why when the sign-off is refused", async () => {
  const calls = await show(held, {
    ...claimRoutes(held),
    "/api/handlers": HANDLERS,
  });
  await screen.findByRole("option", { name: "Dana Whitfield" });
  fireEvent.change(screen.getByLabelText("Signing off as"), {
    target: { value: "HND-01" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Sign off" }));
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toBe(`No answer for ${SIGN_OFF}`);
  expect(calls.some((call) => call.path === SIGN_OFF)).toBe(true);
  const button = screen.getByRole<HTMLButtonElement>("button", {
    name: "Sign off",
  });
  expect(button.disabled).toBe(false);
});

it.each<Status>(["waiting", "in_progress", "decided"])(
  "has no sign-off control while a claim is %s",
  async (status) => {
    const shown = { ...claim, status, decision: approval };
    await show(shown, { ...claimRoutes(shown), "/api/handlers": HANDLERS });
    expect(screen.queryByRole("button", { name: "Sign off" })).toBeNull();
    expect(screen.queryByLabelText("Signing off as")).toBeNull();
  },
);
