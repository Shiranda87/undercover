import type { DecisionKind, Status } from "./api";

export const STATUS_LABELS: Record<Status, string> = {
  waiting: "Waiting",
  in_progress: "In progress",
  waiting_for_sign_off: "Waiting for sign-off",
  decided: "Decided",
};

export const DECISION_LABELS: Record<DecisionKind, string> = {
  approve: "Approved",
  decline: "Declined",
  refer: "Referred",
};

const dollars = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
});
const days = new Intl.DateTimeFormat("en-US", {
  dateStyle: "medium",
  timeZone: "UTC",
});
const moments = new Intl.DateTimeFormat("en-US", {
  dateStyle: "medium",
  timeStyle: "short",
});
const clock = new Intl.DateTimeFormat("en-US", { timeStyle: "medium" });

export function money(amount: number): string {
  return dollars.format(amount);
}

/** A date from the records, such as 2026-06-24. */
export function day(date: string): string {
  return days.format(new Date(date));
}

/** A date and time, in the reader's own time zone. */
export function moment(time: string): string {
  return moments.format(new Date(time));
}

/** A time of day, in the reader's own time zone. */
export function timeOfDay(time: string): string {
  return clock.format(new Date(time));
}

/** A name from the records, such as trip_delay, as words. */
export function words(name: string): string {
  const spaced = name.replaceAll("_", " ");
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

/** A plan limit, such as trip_delay_waiting_hours, with its value. */
export function limit(name: string, value: string | number): [string, string] {
  if (name.endsWith("_waiting_hours")) {
    const label = words(name.replace("_waiting_hours", " waiting period"));
    return [label, `${String(value)} hours`];
  }
  return [words(name.replace("_max", " maximum")), money(Number(value))];
}

export function decided(decision: DecisionKind, payout: number | null): string {
  const label = DECISION_LABELS[decision];
  return payout === null ? label : `${label} ${money(payout)}`;
}
