import { Fragment } from "react";
import { Link } from "react-router-dom";

import { Badge, Button, Card, PageHeader } from "../components/ui";
import { GateResultPanel } from "../components/gate";
import { useGateCheck, usePicks } from "../hooks/queries";
import type { WeeklyPick } from "../types";
import { fmtUsd, pickBadgeTone, splitStrategies } from "../utils";

/** Whole days from today to an ISO date, or null when the date is missing, invalid or past. */
function daysUntil(iso: string | null | undefined): number | null {
  if (!iso) return null;
  const end = new Date(`${iso}T00:00:00`);
  if (Number.isNaN(end.getTime())) return null;
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const days = Math.round((end.getTime() - today.getTime()) / 86_400_000);
  return days > 0 ? days : null;
}

function PickCard({ pick }: { pick: WeeklyPick }) {
  const gate = useGateCheck();
  const option = pick.side !== "stock";
  const contract = option && pick.strike !== null;
  const exits = pick.target_price !== null && pick.stop_loss !== null;
  const days = daysUntil(pick.expiry);
  const note = !option
    ? "Target and stop are not set for share picks."
    : `${pick.contract_note ?? "No contract was chosen for this pick."} The gate cannot verify the spread or open interest without one.`;

  return (
    <Card
      title={
        <span>
          {`${pick.symbol} ${pick.side.toUpperCase()}${pick.strike ? ` ${pick.strike}` : ""}`}
          {pick.underlying_price != null && (
            <span className="ml-3 text-sm font-normal text-gray-500">
              <span className="text-amber-600 font-medium">${pick.underlying_price}</span>
              {pick.delta != null && ` · Δ${Math.abs(pick.delta).toFixed(2)}`}
            </span>
          )}
        </span>
      }
      subtitle={
        <span>
          {pick.company_name ? (
            <Link to={`/analyze/${pick.symbol}`} className="text-indigo-600 hover:underline">
              {pick.company_name}
            </Link>
          ) : (
            <Link to={`/analyze/${pick.symbol}`} className="text-indigo-600 hover:underline">
              {pick.symbol}
            </Link>
          )}
          {pick.sector && <span className="ml-1 text-gray-500">· {pick.sector}</span>}
          {pick.expiry && ` · Expires ${pick.expiry}${days ? ` (${days} days)` : ""}`}
        </span>
      }
      actions={<Badge tone={pickBadgeTone(pick.confidence)} className="whitespace-nowrap">{Math.round(pick.confidence * 100)}% confidence</Badge>}
    >
      <p className="text-sm text-gray-700">
        {splitStrategies(pick.rationale).parts.map((part, i) => (
          <Fragment key={part.name}>
            {i > 0 && " / "}
            {part.slug ? (
              <Link
                to={`/strategies/${part.slug}?pick=${encodeURIComponent(pick.id)}`}
                className="text-indigo-600 hover:underline"
              >
                {part.name}
              </Link>
            ) : (
              part.name
            )}
          </Fragment>
        ))}
        {splitStrategies(pick.rationale).rest}
      </p>
      <dl className="mt-3 grid grid-cols-4 gap-2 text-sm">
        <div>
          <dt className="text-xs text-gray-500">{contract ? "Credit" : exits ? "Entry" : "Share price"}</dt>
          <dd className="font-medium">{pick.entry_price}</dd>
        </div>
        {exits && (
          <>
            <div>
              <dt className="text-xs text-gray-500">{contract ? "Buy back at" : "Target"}</dt>
              <dd className="font-medium text-green-700">{pick.target_price}</dd>
            </div>
            <div>
              <dt className="text-xs text-gray-500">Stop</dt>
              <dd className="font-medium text-red-700">{pick.stop_loss}</dd>
            </div>
            <div>
              <dt className="text-xs text-gray-500">Expected value</dt>
              <dd className={`font-medium ${(pick.ev ?? 0) >= 0 ? "text-green-700" : "text-red-700"}`}>
                {pick.ev === null || pick.ev === undefined ? "—" : fmtUsd(pick.ev)}
              </dd>
            </div>
          </>
        )}
      </dl>
      {!exits && <p className="mt-2 text-xs text-gray-500">{note}</p>}
      <div className="mt-3 flex items-center justify-between gap-4">
        {pick.generated_at ? (
          <p className="text-xs text-gray-400">
            Quoted {new Date(pick.generated_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}
          </p>
        ) : (
          <span />
        )}
        <Button
          size="sm"
          variant="secondary"
          loading={gate.isPending}
          onClick={() =>
            gate.mutate({
              symbol: pick.symbol,
              trade_type: pick.side,
              strike: option ? pick.strike : null,
              expiry: option ? pick.expiry : null,
            })
          }
        >
          Check gate
        </Button>
      </div>
      {gate.data && (
        <div className="mt-3">
          <GateResultPanel
            clear={gate.data.clear}
            status={gate.data.status}
            reasons={gate.data.reasons}
            notEvaluated={gate.data.not_evaluated}
          />
        </div>
      )}
      {gate.isError && (
        <p role="alert" className="mt-3 text-sm text-red-600">
          Could not check the gate. Try again.
        </p>
      )}
    </Card>
  );
}

export function PicksPage() {
  const picks = usePicks();

  return (
    <div className="space-y-4">
      <PageHeader
        title="Weekly Picks"
        subtitle={
          picks.data?.week_of
            ? `Ideas for the week of ${picks.data.week_of}, best expected value first. Always check the gate before trading.`
            : "Weekly ideas, generated by the scheduler after Friday's market close."
        }
      />
      {picks.isLoading ? (
        <p className="text-sm text-gray-500">Loading picks…</p>
      ) : picks.isError ? (
        <p role="alert" className="text-sm text-red-600">
          Could not load the picks. Try refreshing.
        </p>
      ) : (picks.data?.data.length ?? 0) === 0 ? (
        <Card>
          <p className="text-sm text-gray-600">
            No picks yet. They appear after the weekly job has run (Fridays, after the market close).
          </p>
        </Card>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {picks.data?.data.map((p) => (
            <PickCard key={p.id} pick={p} />
          ))}
        </div>
      )}
    </div>
  );
}
