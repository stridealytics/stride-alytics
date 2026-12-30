import type { AiVerdict } from "./types";

export const TONES: Record<AiVerdict, "green" | "yellow" | "red"> = {
  support: "green",
  caution: "yellow",
  avoid: "red",
};

export const LABELS: Record<AiVerdict, string> = {
  support: "Support",
  caution: "Caution",
  avoid: "Avoid",
};

export const TAG_LABELS: Record<string, string> = {
  earnings: "Earnings",
  trend: "Trend",
  volatility: "Volatility",
  liquidity: "Liquidity",
  valuation: "Valuation",
  balance_sheet: "Balance Sheet",
  news: "News",
  market: "Market",
  event: "Event",
  data_gap: "Missing Data",
};
