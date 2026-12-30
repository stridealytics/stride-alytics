import { useState } from "react";

import { CurrentPrice } from "../components/picks/CurrentPrice";
import { PickCard } from "../components/picks/PickCard";
import { Badge, Card, PageHeader } from "../components/ui";
import { ErrorState } from "../components/ui/ErrorState";
import { Spinner } from "../components/ui/Spinner";
import { AiTopPicksPanel } from "../features/ai/AiTopPicksPanel";
import { useDailyPicks } from "../hooks/queries";
import type { DailyPick, DroppedPick } from "../types";

/** Today's date in New York, as YYYY-MM-DD. */
const newYorkToday = () =>
  new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York" }).format(new Date());

/** The weekday before an ISO date. Holidays are not known here. */
function weekdayBefore(iso: string): string {
  const day = new Date(`${iso}T12:00:00Z`);
  do day.setUTCDate(day.getUTCDate() - 1);
  while (day.getUTCDay() === 0 || day.getUTCDay() === 6);
  return day.toISOString().slice(0, 10);
}

const strategyOf = (pick: DailyPick) => pick.rationale.split(";")[0];

const SORTS = {
  score: { label: "Daily Score", compare: (a: DailyPick, b: DailyPick) => a.daily_rank - b.daily_rank },
  move: {
    label: "Today's Move",
    compare: (a: DailyPick, b: DailyPick) =>
      Math.abs(b.price_change_pct ?? 0) - Math.abs(a.price_change_pct ?? 0),
  },
  confidence: { label: "Confidence", compare: (a: DailyPick, b: DailyPick) => b.confidence - a.confidence },
};

function Badges({ pick }: { pick: DailyPick }) {
  const move = pick.price_change_pct;
  const since = pick.compared_to && pick.compared_to !== weekdayBefore(pick.pick_date) ? pick.compared_to : null;
  return (
    <div className="mb-2 space-y-1">
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <Badge tone={pick.day_status === "new" ? "green" : "gray"}>
          {pick.day_status === "new" ? "New" : `Day ${pick.days_listed}`}
        </Badge>
        <span className="font-medium text-gray-800">Daily Score {pick.daily_score}</span>
        {move !== null && (
          <span className={move < 0 ? "text-red-700" : "text-green-700"}>
            {move > 0 ? "+" : ""}
            {move.toFixed(1)}% {since ? `Since ${since}` : "Today"}
          </span>
        )}
        {pick.wait_reason && <Badge tone="yellow">Wait</Badge>}
        {pick.in_weekly && <Badge tone="gray">Also In Weekly</Badge>}
        {pick.open_trade && <Badge tone="yellow">Open Trade</Badge>}
      </div>
      {pick.wait_reason && <p className="text-xs text-amber-800">{pick.wait_reason}</p>}
    </div>
  );
}

function Dropped({ dropped }: { dropped: DroppedPick[] }) {
  const groups = [
    { reason: "screen", label: "No Longer Passes The Screen" },
    { reason: "ranked_out", label: "Ranked Out Of Top 30" },
  ] as const;
  return (
    <details className="rounded-lg border border-slate-200 bg-white px-4 py-3 text-sm">
      <summary className="cursor-pointer font-medium">Dropped Today ({dropped.length})</summary>
      {groups.map(({ reason, label }) => {
        const symbols = dropped.filter((d) => d.reason === reason).map((d) => d.symbol);
        return symbols.length ? (
          <p key={reason} className="mt-2">
            <span className="text-gray-500">{label}: </span>
            {symbols.join(", ")}
          </p>
        ) : null;
      })}
    </details>
  );
}

function Select({ label, value, options, onChange }: {
  label: string;
  value: string;
  options: { value: string; label: string }[];
  onChange: (value: string) => void;
}) {
  return (
    <label className="flex items-center gap-1.5">
      <span className="text-gray-500">{label}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="rounded-md border border-slate-300 bg-white px-2 py-1"
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  );
}

export function DailyPicksPage() {
  const query = useDailyPicks();
  const [newOnly, setNewOnly] = useState(false);
  const [hideWait, setHideWait] = useState(false);
  const [strategy, setStrategy] = useState("");
  const [sector, setSector] = useState("");
  const [sort, setSort] = useState<keyof typeof SORTS>("score");

  const picks = query.data?.data ?? [];
  const day = query.data?.pick_date;
  const shown = [...picks]
    .filter(
      (p) =>
        (!newOnly || p.day_status === "new") &&
        (!hideWait || !p.wait_reason) &&
        (!strategy || strategyOf(p) === strategy) &&
        (!sector || p.sector === sector),
    )
    // Picks the market block rules out stay last, whatever the order.
    .sort((a, b) => Number(!!a.blocked_reason) - Number(!!b.blocked_reason) || SORTS[sort].compare(a, b));
  const quoted = picks[0]?.generated_at;
  const all = (values: (string | null | undefined)[]) => [
    { value: "", label: "All" },
    ...[...new Set(values.filter((v): v is string => !!v))].sort().map((v) => ({ value: v, label: v })),
  ];

  return (
    <div className="space-y-4">
      <PageHeader
        title="Daily Picks"
        subtitle={
          day
            ? `Ideas for ${day} · ${picks.length} Picks · ${picks.filter((p) => p.day_status === "new").length} New · ${picks.filter((p) => p.wait_reason).length} Wait${quoted ? ` · Quoted ${new Date(quoted).toLocaleTimeString(undefined, { timeStyle: "short" })}` : ""}. Always check the gate before trading.`
            : "Daily ideas, published each trading day after the screener runs."
        }
      />
      {day && day !== newYorkToday() && (
        <p role="alert" className="rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          This list is from {day}, not today. Prices and premiums may have changed.
        </p>
      )}
      {picks.length > 0 && <AiTopPicksPanel list="daily" />}
      {query.isLoading ? (
        <Spinner page label="Loading picks…" />
      ) : query.isError ? (
        <ErrorState page onRetry={() => void query.refetch()}>Could not load the picks.</ErrorState>
      ) : picks.length === 0 ? (
        <Card>
          <p className="text-sm text-gray-600">
            No daily picks yet. They appear after the daily job has run on a trading day.
          </p>
        </Card>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-4 text-sm">
            <label className="flex items-center gap-1.5">
              <input type="checkbox" checked={newOnly} onChange={(e) => setNewOnly(e.target.checked)} />
              New Only
            </label>
            <label className="flex items-center gap-1.5">
              <input type="checkbox" checked={hideWait} onChange={(e) => setHideWait(e.target.checked)} />
              Hide Wait
            </label>
            <Select label="Strategy" value={strategy} options={all(picks.map(strategyOf))} onChange={setStrategy} />
            <Select label="Sector" value={sector} options={all(picks.map((p) => p.sector))} onChange={setSector} />
            <Select
              label="Sort By"
              value={sort}
              options={Object.entries(SORTS).map(([value, s]) => ({ value, label: s.label }))}
              onChange={(v) => setSort(v as keyof typeof SORTS)}
            />
          </div>
          {shown.length === 0 ? (
            <p className="text-sm text-gray-600">No picks match these filters.</p>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
              {shown.map((p) => (
                <PickCard
                  key={p.id}
                  pick={p}
                  list="daily"
                  badges={<Badges pick={p} />}
                  extra={<CurrentPrice pick={p} />}
                />
              ))}
            </div>
          )}
        </>
      )}
      {(query.data?.dropped.length ?? 0) > 0 && <Dropped dropped={query.data?.dropped ?? []} />}
    </div>
  );
}
