import { expect, it } from "vitest";
import {
  STATUS_LABELS,
  day,
  decided,
  limit,
  moment,
  money,
  timeOfDay,
  words,
} from "./format";

it("writes money in US dollars", () => {
  expect(money(1250)).toBe("$1,250.00");
  expect(money(61)).toBe("$61.00");
  expect(money(3750.5)).toBe("$3,750.50");
});

it("writes a date from the records", () => {
  expect(day("2026-06-24")).toBe("Jun 24, 2026");
  expect(day("2026-01-01")).toBe("Jan 1, 2026");
});

it("writes a time in the reader's time zone", () => {
  expect(moment("2026-12-08T16:43:31+00:00")).toContain("2026");
  expect(timeOfDay("2026-12-08T16:43:31+00:00")).toContain(":43:31");
});

it("writes a name from the records as words", () => {
  expect(words("trip_delay")).toBe("Trip delay");
  expect(words("approved")).toBe("Approved");
});

it("labels each state of a claim", () => {
  expect(STATUS_LABELS.waiting).toBe("Waiting");
  expect(STATUS_LABELS.in_progress).toBe("In progress");
  expect(STATUS_LABELS.waiting_for_sign_off).toBe("Waiting for sign-off");
  expect(STATUS_LABELS.decided).toBe("Decided");
});

it("labels a plan limit with its value", () => {
  expect(limit("trip_delay_waiting_hours", 6)).toEqual([
    "Trip delay waiting period",
    "6 hours",
  ]);
  expect(limit("trip_delay_max", 800)).toEqual([
    "Trip delay maximum",
    "$800.00",
  ]);
  expect(limit("deductible", 50)).toEqual(["Deductible", "$50.00"]);
});

it("writes a decision with its payout", () => {
  expect(decided("approve", 420)).toBe("Approved $420.00");
  expect(decided("decline", null)).toBe("Declined");
  expect(decided("refer", null)).toBe("Referred");
});
