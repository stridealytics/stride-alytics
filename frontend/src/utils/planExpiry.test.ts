import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { planExpiry } from "./pickTrade";

const EXPIRIES = ["2027-01-08", "2027-01-15", "2027-01-29", "2027-02-19"];

describe("planExpiry", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-22T12:00:00"));
  });
  afterEach(() => vi.useRealTimers());

  it("keeps the usual expiry when there is no earnings date, or it is far off", () => {
    expect(planExpiry(EXPIRIES, 45, 60, null, true)).toEqual({ expiry: "2027-02-19", shortTerm: false, note: null });
    expect(planExpiry(EXPIRIES, 45, 60, "2027-06-01", true).expiry).toBe("2027-02-19");
  });

  it("moves the expiry to the latest one ending 5 days before earnings", () => {
    const plan = planExpiry(EXPIRIES, 45, 60, "2027-02-03", true);
    expect(plan.expiry).toBe("2027-01-29");
    expect(plan.shortTerm).toBe(false);
    expect(plan.note).toContain("Feb 3, 2027");
    // Earnings on Jan 29 or sooner leave only Jan 15 (24 days) ending 5 days before.
    expect(planExpiry(EXPIRIES, 45, 60, "2027-01-25", true).expiry).toBe("2027-01-15");
  });

  it("offers a labelled short-term expiry only when allowed", () => {
    const allowed = planExpiry(EXPIRIES, 45, 60, "2027-01-14", true);
    expect(allowed).toMatchObject({ expiry: "2027-01-08", shortTerm: true });
    const blocked = planExpiry(EXPIRIES, 45, 60, "2027-01-14", false);
    expect(blocked.expiry).toBeNull();
    expect(blocked.note).toContain("Check again after Jan 14, 2027");
  });
});
