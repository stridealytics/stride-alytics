import { Fragment } from "react";
import { Link } from "react-router-dom";

import { AiPickNote } from "../features/ai/AiPickNote";
import { AiTopPicksPanel } from "../features/ai/AiTopPicksPanel";
import { Badge, Button, Card, PageHeader } from "../components/ui";
import { GateResultPanel } from "../components/gate";
import { SpreadSummary } from "../components/SpreadSummary";
import { WatchOnlyNotice } from "../components/WatchOnlyNotice";
import { useGateCheck, usePicks } from "../hooks/queries";
import type { WeeklyPick } from "../types";
import { fmtUsd, pickBadgeTone, pickDetails, splitStrategies } from "../utils";
import { Spinner } from "../components/ui/Spinner";
import { ErrorState } from "../components/ui/ErrorState";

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
  const blocked = pick.blocked_reason;
  const exits = pick.target_price !== null && pick.stop_loss !== null;
  const spread = pick.spread;
  const expiry = spread?.expiry ?? pick.expiry;
  const days = daysUntil(expiry);
  const note = !option
    ? "Target and stop are not set for share picks."
    : `${pick.contract_note ?? "No contract was chosen for this pick."} The gate cannot verify the spread or open interest without one.`;

  return (
    <Card
      className="flex flex-col"
      bodyClassName="flex flex-1 flex-col"
      title={
        <span>
          {`${pick.symbol} ${spread ? "SPREAD" : pick.side.toUpperCase()}${pick.strike ? ` ${pick.strike}` : ""}${pick.long_strike ? `/${pick.long_strike}` : ""}`}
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
          {expiry && ` · Expires ${expiry}${days ? ` (${days} days)` : ""}`}
        </span>
      }
      actions={<Badge tone={pickBadgeTone(pick.confidence)} className="whitespace-nowrap">{Math.round(pick.confidence * 100)}% confidence</Badge>}
    >
      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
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
        </p>
        {pick.generated_at && (
          <p className="ml-auto text-xs text-gray-400">
            Quoted {new Date(pick.generated_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}
          </p>
        )}
      </div>
      <dl className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-xs">
        {pickDetails(splitStrategies(pick.rationale).rest).map((d) => (
          <div key={d.label + d.value} className="flex gap-1">
            {d.label && <dt className="text-gray-500">{d.label}:</dt>}
            <dd className="font-medium text-gray-800">{d.value}</dd>
          </div>
        ))}
      </dl>
      {spread && (
        <div className="mt-3">
          <SpreadSummary spread={spread} />
          <p className="mt-2 text-xs text-gray-500">The gate check does not cover this structure yet.</p>
        </div>
      )}
      <dl className={spread ? "hidden" : "mt-3 grid grid-cols-4 gap-2 text-sm"}>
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
      {/* Bottom of the card: notices, the AI review, then Check Gate, level across a row. */}
      <div className="mt-auto pt-3">
        {(blocked || (!exits && !spread)) && (
          <div className="space-y-2">
            {!exits && !spread && (
              <p className="text-xs text-gray-500">
                {note}{" "}
                <Link to={`/analyze/${pick.symbol}`} className="text-indigo-600 hover:underline">
                  See Strategies for {pick.symbol}
                </Link>
              </p>
            )}
            {blocked && <WatchOnlyNotice reason={blocked} tags={pick.blocked_tags} />}
          </div>
        )}
        <AiPickNote symbol={pick.symbol} className="mt-3" paused={!!blocked} />
        {!blocked && !spread && (
          <div className="mt-3 flex justify-end">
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
                  ...(pick.long_strike ? { long_strike: pick.long_strike, credit: pick.entry_price } : {}),
                })
              }
            >
              Check Gate
            </Button>
          </div>
        )}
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
      </div>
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
            ? `Ideas for the week of ${picks.data.week_of}, highest confidence first, then expected value. Always check the gate before trading.`
            : "Weekly ideas, generated by the scheduler after Friday's market close."
        }
      />
      {/* Kept apart from the picks: an opinion that changes none of them. */}
      {(picks.data?.data.length ?? 0) > 0 && <AiTopPicksPanel />}
      {picks.isLoading ? (
        <Spinner page label="Loading picks…" />
      ) : picks.isError ? (
        <ErrorState page onRetry={() => void picks.refetch()}>Could not load the picks.</ErrorState>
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
