import type { Claim, Customer, Policy, QueueRow } from "../src/api";

export const claim: Claim = {
  claim_id: "CLM-1001",
  policy_id: "POL-2001",
  customer_id: "CUS-3001",
  claim_type: "trip_delay",
  submitted_on: "2026-06-24",
  incident_date: "2026-06-18",
  incident_location: "Rome, Italy",
  summary: "Flight home canceled by the airline",
  story: "My flight home from Rome was canceled.",
  items: [
    { description: "Airport hotel", category: "accommodation", amount: 245 },
    { description: "Dinner and breakfast", category: "meals", amount: 175 },
  ],
  amount_claimed: 420,
  documents: [
    {
      name: "Cancellation notice",
      type: "carrier_report",
      content: "Flight MA 611 was canceled because of crew availability.",
    },
  ],
  status: "waiting",
  decision: null,
  payment: null,
  sign_off: null,
};

export const approval = {
  decision: "approve" as const,
  payout: 420,
  reason: "The delay ran past the waiting period.",
  policy_section: "3. Trip Delay",
  decided_at: "2026-12-08T16:43:31+00:00",
};

export const policy: Policy = {
  policy_id: "POL-2001",
  plan: "premium",
  add_ons: ["electronics_plus"],
  purchased_on: "2026-04-22",
  trip: {
    destination: "Rome, Italy",
    departs_on: "2026-06-10",
    returns_on: "2026-06-18",
    trip_cost: 3100,
  },
  travelers: ["Maya Patel"],
  limits: {
    plan: "premium",
    name: "UnderCover Premium",
    trip_delay_waiting_hours: 6,
    trip_delay_max: 800,
    deductible: 50,
  },
};

export const customer: Customer = {
  customer_id: "CUS-3001",
  name: "Maya Patel",
  customer_since: "2023-04-11",
  previous_claims: [
    {
      claim_id: "CLM-0412",
      filed_on: "2024-08-19",
      claim_type: "baggage_delay",
      summary: "Checked bag arrived 30 hours late",
      outcome: "approved",
      amount_paid: 140,
    },
  ],
};

export function row(changes: Partial<QueueRow>): QueueRow {
  return {
    claim_id: "CLM-1001",
    customer: "Maya Patel",
    claim_type: "trip_delay",
    summary: "Flight home canceled by the airline",
    amount_claimed: 420,
    submitted_on: "2026-06-24",
    status: "waiting",
    decision: null,
    payout: null,
    paid: false,
    ...changes,
  };
}

/** The answers the claim page asks for, with this claim. */
export function claimRoutes(shown: Claim): Record<string, unknown> {
  return {
    "/api/claims/CLM-1001": shown,
    "/api/claims/CLM-1001/steps": [],
    "/api/policies/POL-2001": policy,
    "/api/customers/CUS-3001": customer,
  };
}
