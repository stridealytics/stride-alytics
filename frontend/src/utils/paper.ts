import type { RecommendationRow, RecommendationStatus } from "../types";

export const STRATEGY_NAMES: Record<string, string> = {
  short_put: "Short put",
  call_spread: "Call credit spread",
  iron_condor: "Iron condor",
  bull_call_debit: "Bull call debit spread",
  bear_put_debit: "Bear put debit spread",
};

export const VARIANT_NAMES: Record<string, string> = { A: "target 50%", B: "target 75%" };

type Tone = "gray" | "green" | "red" | "yellow" | "blue";

export const STATUS: Record<RecommendationStatus, { label: string; tone: Tone; meaning: string }> = {
  waiting: { label: "Waiting for entry", tone: "gray", meaning: "No entry or daily price has been recorded yet." },
  in_profit: { label: "In profit", tone: "green", meaning: "Still open. Closing now would make money after fees." },
  behind: {
    label: "Slightly behind",
    tone: "yellow",
    meaning: "Still open, with a loss less than half of the way to the stop.",
  },
  at_risk: {
    label: "At risk",
    tone: "red",
    meaning: "Still open, with a loss at least half of the way to the stop.",
  },
  quote_missing: {
    label: "Quote missing",
    tone: "yellow",
    meaning: "The option could not be priced, so nothing was closed and no price was estimated.",
  },
  target_hit: { label: "Target hit", tone: "green", meaning: "Closed at the profit target." },
  stopped_out: { label: "Stopped out", tone: "red", meaning: "Closed at the stop loss." },
  time_exit: { label: "Time exit", tone: "gray", meaning: "Closed with 21 days left to expiry." },
  no_contract: {
    label: "No contract",
    tone: "gray",
    meaning: "No option contract met the rules, so only the share price move is shown.",
  },
  already_tracked: {
    label: "Already tracked",
    tone: "blue",
    meaning: "A repeat of a trade that was still open, so it is not counted twice.",
  },
  not_tracked: {
    label: "Not tracked",
    tone: "gray",
    meaning: "No paper trade was recorded, for example because this was before tracking began.",
  },
};

/** A time exit is green or red by what it made; every other status has one colour. */
export function statusTone(row: RecommendationRow): Tone {
  if (row.status === "time_exit" && row.pnl !== null) return row.pnl > 0 ? "green" : "red";
  return STATUS[row.status].tone;
}

export function statusMeaning(row: RecommendationRow): string {
  const { meaning } = STATUS[row.status];
  return row.tracked_since ? `${meaning} Tracked since ${row.tracked_since}.` : meaning;
}

export function strategyName(row: RecommendationRow): string {
  const name = (row.strategy && STRATEGY_NAMES[row.strategy]) || row.strategy_name || "Screened candidate";
  return row.variant ? `${name} (${VARIANT_NAMES[row.variant] ?? row.variant})` : name;
}

export function money(value: number | null): string {
  if (value === null) return "—";
  return `${value < 0 ? "-" : ""}$${Math.abs(value).toFixed(2)}`;
}

/** Totals of the trades shown. Version B of a debit spread is the same entry as A, so it is left out. */
export function totals(rows: RecommendationRow[]) {
  const counted = rows.filter((r) => r.variant !== "B");
  const closed = counted.filter((r) => r.result !== null);
  const wins = closed.filter((r) => r.result === "success").length;
  const open = counted.filter((r) => ["in_profit", "behind", "at_risk", "quote_missing"].includes(r.status));
  return {
    open: open.length,
    closed: closed.length,
    winRate: closed.length ? Math.round((wins / closed.length) * 100) : null,
    closedProfit: closed.reduce((sum, r) => sum + (r.pnl ?? 0), 0),
    openProfit: open.reduce((sum, r) => sum + (r.pnl ?? 0), 0),
  };
}

function cell(value: string | number | null): string {
  if (value === null) return "";
  // A leading =, + or @ would make a spreadsheet read text as a formula.
  const text = typeof value === "string" && /^[=+@-]/.test(value) ? `'${value}` : String(value);
  return `"${text.replace(/"/g, '""')}"`;
}

export function toCsv(rows: RecommendationRow[]): string {
  const header = [
    "Recommended week", "Ticker", "Company", "Strategy", "List", "Price then", "Price now", "Change %",
    "Breakeven", "Short strike", "Close by", "Expiry", "Status", "Profit/loss $", "Profit/loss %",
    "Result", "Held to expiry $",
  ];
  const lines = rows.map((r) =>
    [
      r.week_of, r.symbol, r.company_name, strategyName(r), r.published ? "Published" : "Filtered out",
      r.price_then, r.price_now, r.price_change, r.breakevens.join(" / "), r.short_strikes.join(" / "),
      r.time_exit, r.expiry, STATUS[r.status].label, r.pnl, r.pnl_percent, r.result, r.expiry_pnl,
    ].map(cell).join(","),
  );
  return [header.map(cell).join(","), ...lines].join("\r\n");
}
