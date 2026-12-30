import type { ReactNode } from "react";

import { TITLES } from "../../constants/titles";
import { useMasterGate } from "../../hooks/queries";
import type { GateReason, MasterGate } from "../../types";
import { fmtUsd } from "../../utils";
import { ErrorState } from "../ui/ErrorState";
import { Spinner } from "../ui/Spinner";

/** Warn (without blocking) when SPY is less than this far above its 200-day average. */
const WARNING_MARGIN_PCT = 2;
const TREND_RULE = "BR-010";
const CORRELATION_RULE = "BR-013";

const TONES = {
  blocked: "border-red-300 bg-red-50 text-red-900",
  warning: "border-amber-300 bg-amber-50 text-amber-900",
  clear: "border-green-300 bg-green-50 text-green-900",
  unknown: "border-gray-300 bg-gray-100 text-gray-800",
};

interface Spy {
  price: number;
  average: number;
  /** Distance from the average in percent; negative when below. */
  gapPct: number;
  date: string | null;
}

function spyOf({ regime }: MasterGate): Spy | null {
  const { spy_price: price, spy_ma200: average, spy_date: date } = regime;
  if (!price || !average) return null;
  return { price, average, gapPct: (price / average - 1) * 100, date: date ?? null };
}

// The date has no time zone, so format it as UTC to keep the same calendar day.
const shortDate = (iso: string) =>
  new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });

function Card({
  tone,
  title,
  aside,
  children,
}: {
  tone: keyof typeof TONES;
  title: string;
  aside?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <div role="status" className={`rounded-lg border px-4 py-3 text-sm space-y-1.5 ${TONES[tone]}`}>
      <div className="flex items-start justify-between gap-4">
        <p className="text-base font-bold">{title}</p>
        {aside}
      </div>
      {children}
    </div>
  );
}

/** Rule IDs, kept out of the way in a popover so opening it moves nothing. */
function Details({ reasons, notEvaluated }: { reasons: GateReason[]; notEvaluated: string[] }) {
  const others = notEvaluated.filter((id) => id !== CORRELATION_RULE);
  if (!reasons.length && !notEvaluated.length) return null;
  return (
    <details className="relative shrink-0 text-xs">
      <summary className="cursor-pointer list-none underline [&::-webkit-details-marker]:hidden">
        Details
      </summary>
      <div className="absolute right-0 top-full z-10 mt-1 w-64 space-y-1 rounded-md border border-gray-300 bg-white px-3 py-2 text-gray-800 shadow-sm">
        {reasons.map((r) => (
          <p key={r.rule_id}>
            <span className="font-mono">{r.rule_id}</span>: {r.message}
          </p>
        ))}
        {notEvaluated.includes(CORRELATION_RULE) && (
          <p>Correlation ({CORRELATION_RULE}) is checked when you enter a symbol.</p>
        )}
        {others.length > 0 && <p>Not evaluated yet: {others.join(", ")}</p>}
      </div>
    </details>
  );
}

function RetryButton({ onRetry }: { onRetry: () => void }) {
  return (
    <button
      type="button"
      onClick={onRetry}
      className="min-h-11 rounded-md border border-gray-500 bg-white px-5 font-semibold text-gray-900"
    >
      Retry
    </button>
  );
}

function BlockedCard({ gate, onRetry }: { gate: MasterGate; onRetry: () => void }) {
  const { reasons } = gate;
  const spy = spyOf(gate);
  const unverified = reasons.length > 0 && reasons.every((r) => r.kind === "data");
  const downtrend = reasons.some((r) => r.rule_id === TREND_RULE);
  // The trend rule gets its own wording; every other reason is listed as the server wrote it.
  const listed = reasons.filter((r) => r.rule_id !== TREND_RULE);

  let title: string = TITLES.GATE.NEW_TRADES_PAUSED;
  if (!gate.enforce_gate) title = TITLES.GATE.GATE_ENFORCEMENT_OFF;
  else if (unverified) title = TITLES.GATE.NEW_TRADES_PAUSED_DATA_UNAVAILABLE;
  else if (downtrend) title = TITLES.GATE.NEW_TRADES_PAUSED_DOWNTREND;

  return (
    <Card
      tone={unverified ? "unknown" : "blocked"}
      title={title}
      aside={<Details reasons={reasons} notEvaluated={gate.not_evaluated} />}
    >
      {downtrend &&
        (spy ? (
          <p>
            SPY is at <strong>{spy.price.toFixed(2)}</strong>,{" "}
            <strong>{Math.abs(spy.gapPct).toFixed(1)}% below</strong> its 200-day average of{" "}
            {spy.average.toFixed(2)}
            {spy.date && ` (as of ${shortDate(spy.date)})`}.
          </p>
        ) : (
          <p>SPY is below its 200-day average.</p>
        ))}
      {listed.length > 0 && (
        <ul className="list-disc pl-5">
          {listed.map((r) => (
            <li key={r.rule_id}>
              {r.message}
              {r.kind === "data" && !unverified && (
                <span className="ml-1 text-xs italic">(could not verify)</span>
              )}
            </li>
          ))}
        </ul>
      )}
      <div className="flex flex-wrap gap-x-8 gap-y-1">
        {downtrend && (
          <p>
            <strong>Clears when:</strong> SPY closes above its 200-day average 3 days in a row
            {listed.length > 0 && " and the items above are resolved"}.
          </p>
        )}
        <p>
          <strong>Still available:</strong> viewing and managing your open positions.
        </p>
      </div>
      {reasons.some((r) => r.kind === "data") && <RetryButton onRetry={onRetry} />}
    </Card>
  );
}

/** The rules that allow one thing only in a confirmed downtrend (BR-110–117). */
function DowntrendCard({ gate }: { gate: MasterGate }) {
  return (
    <Card
      tone="warning"
      title="Downtrend mode: only call credit spreads"
      aside={<Details reasons={[]} notEvaluated={gate.not_evaluated} />}
    >
      <p className="rounded border-l-4 border-green-600 bg-green-50 text-green-900 px-3 py-1.5">
        <strong>Allowed:</strong> Call credit spreads on SPY, QQQ, or IWM that expire in 30–45 days, with a sold-call
        delta of 0.15–0.20, at half your usual size.
      </p>
      <p className="rounded border-l-4 border-red-600 bg-red-50 text-red-900 px-3 py-1.5">
        <strong>Never:</strong> Naked calls, leveraged inverse ETFs, or new bullish trades (such as short puts
        and PMCC).
      </p>
      <p className="rounded border-l-4 border-blue-600 bg-blue-50 text-blue-900 px-3 py-1.5">
        <strong>Clears when:</strong> SPY closes above its 200-day average three days in a row.
      </p>
    </Card>
  );
}

function ClearCard({ gate }: { gate: MasterGate }) {
  const spy = spyOf(gate);
  const details = <Details reasons={[]} notEvaluated={gate.not_evaluated} />;

  if (spy && spy.gapPct >= 0 && spy.gapPct < WARNING_MARGIN_PCT) {
    return (
      <Card tone="warning" title={TITLES.GATE.TRADING_ALLOWED_WEAKENING} aside={details}>
        <p>
          SPY is at <strong>{spy.price.toFixed(2)}</strong>, only{" "}
          <strong>{spy.gapPct.toFixed(1)}% above</strong> its 200-day average of{" "}
          {spy.average.toFixed(2)}
          {spy.date && ` (as of ${shortDate(spy.date)})`}.
        </p>
        <p>
          <strong>Blocks if:</strong> SPY falls below its 200-day average.
        </p>
      </Card>
    );
  }
  return (
    <Card tone="clear" title={TITLES.GATE.CLEAR_TO_TRADE} aside={details}>
      {spy && spy.gapPct >= 0 && <p>SPY is {spy.gapPct.toFixed(1)}% above its 200-day average.</p>}
    </Card>
  );
}

/**
 * The Master Gate: what is blocked, why, and what clears it (docs: "gate-forward interface").
 * If the gate cannot be determined it is shown as blocked — never assumed clear.
 */
export function GateBanner({ showSummary = true }: { showSummary?: boolean }) {
  const gate = useMasterGate();
  const retry = () => void gate.refetch();

  if (gate.isLoading) {
    return (
      <Spinner label="Checking the Do-Not-Trade gate…" />
    );
  }
  if (gate.isError || !gate.data) {
    return (
      <ErrorState page title={TITLES.GATE.NEW_TRADES_PAUSED_GATE_UNAVAILABLE} onRetry={retry}>
        The gate could not be determined, so trading is treated as blocked.
      </ErrorState>
    );
  }

  const g = gate.data;
  return (
    <div className="space-y-1">
      {!g.clear ? (
        <BlockedCard gate={g} onRetry={retry} />
      ) : g.market_mode === "downtrend" ? (
        <DowntrendCard gate={g} />
      ) : (
        <ClearCard gate={g} />
      )}
      {showSummary ? (
        <p className="text-xs text-gray-500">
          Regime{" "}
          <strong>
            {g.regime.state}
            {g.regime.score !== null && ` (${g.regime.score})`}
          </strong>
          {" · "}Base/Growth {g.layer_split.base}/{g.layer_split.growth}
          {g.growth_locked && " · Growth layer locked"}
          {" · "}Equity {fmtUsd(g.equity)}
          {!g.enforce_gate && " · Gate enforcement is OFF in Settings"}
        </p>
      ) : (
        !g.enforce_gate && <p className="text-xs text-gray-500">Gate enforcement is OFF in Settings</p>
      )}
    </div>
  );
}
