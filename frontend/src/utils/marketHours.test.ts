import { describe, expect, it } from "vitest";

import { isUsMarketOpen, quoteBadge } from "./marketHours";

describe("isUsMarketOpen", () => {
  it("is open during the Eastern session on a weekday", () => {
    expect(isUsMarketOpen(new Date("2026-12-22T15:00:00Z"))).toBe(true); // Tue 10:00 ET
  });

  it("is closed before the open, at the close, and overnight", () => {
    expect(isUsMarketOpen(new Date("2026-12-22T14:29:00Z"))).toBe(false); // 9:29 ET
    expect(isUsMarketOpen(new Date("2026-12-22T21:00:00Z"))).toBe(false); // 16:00 ET
    expect(isUsMarketOpen(new Date("2026-12-23T03:00:00Z"))).toBe(false); // Tue 22:00 ET
  });

  it("is closed on weekends", () => {
    expect(isUsMarketOpen(new Date("2026-12-19T15:00:00Z"))).toBe(false); // Saturday
  });
});

describe("quoteBadge", () => {
  const at = new Date("2026-12-22T15:42:00Z").getTime(); // 10:42 ET
  const time = "Dec 22, 10:42 AM";

  it("is the latest price with its date and time, green while open", () => {
    expect(quoteBadge(at, false, true)).toEqual({ label: "Latest price", time, closed: false, tone: "green" });
  });

  it("notes the closed market with a neutral tone", () => {
    expect(quoteBadge(at, false, false)).toEqual({ label: "Latest price", time, closed: true, tone: "slate" });
  });

  it("is a stale price whenever a refresh failed, even while open", () => {
    expect(quoteBadge(at, true, true)).toEqual({ label: "Stale price", time, closed: false, tone: "amber" });
  });
});
