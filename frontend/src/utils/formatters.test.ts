import { describe, expect, it } from "vitest";

import { fmtCompactUsd, fmtSignedUsd, pnlClass } from "./formatters";

describe("money formatting", () => {
  it("signs gains and losses and leaves zero neutral", () => {
    expect(fmtSignedUsd(25)).toBe("+$25.00");
    expect(fmtSignedUsd(-100)).toBe("-$100.00");
    expect(fmtSignedUsd(0)).toBe("$0.00");
    expect(fmtSignedUsd(null)).toBe("—");
    expect(pnlClass(0)).toBe("text-gray-900");
  });

  it("shortens a market cap", () => {
    expect(fmtCompactUsd(4_921_300_000_000)).toBe("$4.9T");
    expect(fmtCompactUsd(84_000_000_000)).toBe("$84B");
  });
});
