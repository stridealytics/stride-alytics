import { describe, expect, it } from "vitest";

import { isSymbolShaped, parseSymbolList, searchSymbols, toSymbol } from "./symbolSearch";

const list = parseSymbolList(
  "AAPL|Apple Inc.\nAPP|AppLovin Corporation\nAPLE|Apple Hospitality REIT\nAMAT|Applied Materials\nBRK-B|Berkshire Hathaway Inc.\nMLP|Maui Land & Pineapple\n",
);
const symbols = (query: string) => searchSymbols(list, query).map((e) => e.symbol);

describe("symbol search", () => {
  it("puts the exact symbol first, then symbol prefixes, then names", () => {
    expect(symbols("app")[0]).toBe("APP");
    expect(symbols("app")).toEqual(["APP", "AAPL", "APLE", "AMAT"]);
  });

  it("matches the start of a word in the name, not the middle", () => {
    expect(symbols("apple")).toEqual(["AAPL", "APLE"]);
    expect(symbols("hathaway")).toEqual(["BRK-B"]);
  });

  it("accepts a dot for a share class and ignores blank input", () => {
    expect(toSymbol(" brk.b ")).toBe("BRK-B");
    expect(symbols("brk.b")).toEqual(["BRK-B"]);
    expect(symbols("  ")).toEqual([]);
  });

  it("knows which text could be a ticker", () => {
    expect(isSymbolShaped("zzzz")).toBe(true);
    expect(isSymbolShaped("apple inc")).toBe(false);
    expect(isSymbolShaped("1AB")).toBe(false);
  });
});
