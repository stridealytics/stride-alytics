import { Link } from "react-router-dom";

import { useOptionChain, usePicks } from "../../hooks/queries";
import type { OptionChain, StrategySetup, TickerAnalysis, WeeklyPick } from "../../types";
import { buildIdeaTrade, chooseExpiry, fmtUsd, splitStrategies } from "../../utils";
import { PickLegs } from "../PickLegs";
import { WatchOnlyNotice } from "../WatchOnlyNotice";
import { Spinner } from "../ui/Spinner";

/** Every strategy an example can be built for; the ones the analysis did not rank follow the ranked. */
const SLUGS: Record<string, string> = {
  "Put Credit Spread": "put-credit-spread",
  "Call Credit Spread": "call-credit-spread",
  "Iron Condor": "iron-condor",
  "Cash-Secured Put": "cash-secured-put",
};

const longDate = (d: Date) => d.toLocaleDateString("en-US", { dateStyle: "medium" });

/** A real example trade, with its dates, for each recommended strategy. */
export function RecommendedTrades({ a }: { a: TickerAnalysis }) {
  const ideas = a.recommendations;
  const setup = ideas[0]?.setup;
  const ranked = ideas.map((i) => i.strategy);
  const pick = usePicks().data?.data.find((p) => p.symbol === a.symbol);
  const picked = pick ? splitStrategies(pick.rationale).parts.map((p) => p.slug) : [];
  const inPick = (name: string) => picked.includes(SLUGS[name]);
  // Strategies already shown with the pick's contract are not repeated; other pick strategies lead.
  const names = [...ranked, ...Object.keys(SLUGS).filter((name) => !ranked.includes(name))]
    .filter((name) => !(pick && hasContract(pick) && inPick(name)))
    .sort((x, y) => Number(inPick(y)) - Number(inPick(x)));
  // The first request lists the expiries; the second loads the one inside the layer's window.
  const listing = useOptionChain(setup ? a.symbol : "");
  const expiry = setup
    ? chooseExpiry(listing.data?.expiries ?? [], setup.target_dte_min, setup.target_dte_max)
    : null;
  const chain = useOptionChain(expiry ? a.symbol : "", expiry ?? undefined);

  const loading = !!setup && (listing.isLoading || chain.isLoading);
  let message: string | null = null;
  if (!setup) message = a.recommendations_reason ?? "No strategy is recommended right now.";
  else if (loading) message = null;
  else if (listing.isError || chain.isError) message = "Could not load the option chain. Try refreshing.";
  else if (listing.data?.source !== "live") message = "Live option prices are not available right now.";
  else if (!expiry) message = `No expiry is listed ${setup.target_dte_min}–${setup.target_dte_max} days out.`;
  else if (chain.data?.source !== "live") message = "Live option prices are not available right now.";

  return (
    <section className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm tabular-nums shadow-sm">
      <h2 className="mb-2 text-base font-semibold">Recommended Strategies</h2>
      {a.gate.entry_status === "paused" && (
        <p className="mb-2 rounded border border-red-200 bg-red-50 px-2 py-1 text-xs text-red-800">
          New trades are paused. These examples are for review only.
        </p>
      )}
      {pick && <WeeklyPickSummary pick={pick} />}
      {loading ? (
        <Spinner label="Loading live contracts…" />
      ) : message || !chain.data ? (
        <p className="text-slate-600">{message}</p>
      ) : (
        <div className="grid gap-3 grid-cols-[repeat(auto-fit,minmax(min(16rem,100%),1fr))]">
          {names.map((name) => (
            <IdeaTrade
              key={name}
              a={a}
              name={name}
              ranked={ranked.includes(name)}
              inPick={inPick(name)}
              setup={setup!}
              chain={chain.data}
              pricedAt={chain.dataUpdatedAt}
            />
          ))}
        </div>
      )}
      {((!message && chain.data) || (pick && hasContract(pick))) && (
        <p className="mt-3 text-xs text-slate-500">
          Per one contract of each leg, before fees. Bought legs are about $5 further out; a call pick names its own. Check the gate before trading.
        </p>
      )}
    </section>
  );
}

const hasContract = (pick: WeeklyPick) => pick.side !== "stock" && pick.strike !== null && !!pick.expiry;

/** What this week's pick says for the ticker, with its own contract and dates. */
function WeeklyPickSummary({ pick }: { pick: WeeklyPick }) {
  return (
    <div className="mb-3 rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-2">
      <p className="font-semibold">
        Weekly pick:{" "}
        {splitStrategies(pick.rationale).parts.map((p) => p.name).join(" / ")}
      </p>
      <p className="text-xs text-slate-600">
        {hasContract(pick)
          ? `Sell the ${pick.strike} ${pick.side} expiring ${longDate(new Date(`${pick.expiry}T00:00:00`))} for ${fmtUsd(pick.entry_price)} per share`
          : `No contract chosen. ${pick.contract_note ?? ""}`}
        {` · Week of ${longDate(new Date(`${pick.week_of}T00:00:00`))}`}
      </p>
      {hasContract(pick) &&
        splitStrategies(pick.rationale).parts.map(
          ({ name, slug }) =>
            slug && (
              <div key={name} className="mt-2 rounded-lg border border-slate-200 bg-white px-3 py-2">
                <p className="mb-1">
                  <Link
                    to={`/strategies/${slug}?pick=${encodeURIComponent(pick.id)}`}
                    className="font-semibold text-indigo-600 hover:underline"
                  >
                    {name}
                  </Link>
                  <span className="ml-2 text-xs text-slate-500">Expires {pick.expiry}</span>
                </p>
                <PickLegs slug={slug} pick={pick} />
              </div>
            ),
        )}
      {pick.blocked_reason && (
        <div className="mt-2">
          <WatchOnlyNotice reason={pick.blocked_reason} tags={pick.blocked_tags} />
        </div>
      )}
    </div>
  );
}

function IdeaTrade({ a, name, ranked, inPick, setup, chain, pricedAt }: {
  inPick: boolean;
  a: TickerAnalysis;
  name: string;
  ranked: boolean;
  setup: StrategySetup;
  chain: OptionChain;
  pricedAt: number;
}) {
  const { target_delta_min: min, target_delta_max: max } = setup;
  const trade = buildIdeaTrade(name, chain, { min, max });
  const earnings = a.catalysts.find((c) => c.kind === "earnings")?.event_date;

  return (
    <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
      <p className="font-semibold">
        <Link to={`/strategies/${SLUGS[name]}`} className="text-indigo-600 hover:underline">
          {name}
        </Link>
      </p>
      {inPick && <p className="text-xs font-medium text-indigo-700">In this week's pick.</p>}
      {!ranked && <p className="text-xs text-slate-500">Not ranked for this ticker.</p>}
      <p className="text-xs text-slate-500">
        Priced {longDate(new Date(pricedAt))} · Expires {longDate(new Date(`${chain.expiry}T00:00:00`))} ({chain.dte} days)
        {` · ${a.symbol} at ${fmtUsd(chain.spot)}`}
      </p>
      {!trade ? (
        <p className="mt-1 text-slate-600">
          No contracts with delta {min.toFixed(2)}–{max.toFixed(2)} and usable prices for this expiry.
        </p>
      ) : (
        <>
          <table className="mt-1 w-full">
            <tbody className="divide-y divide-slate-200">
              {trade.legs.map((l) => (
                <tr key={`${l.action}-${l.type}-${l.strike}`}>
                  <td className={l.action === "Sell" ? "py-0.5 text-green-700" : "py-0.5 text-slate-500"}>{l.action}</td>
                  <td className="py-0.5 font-mono">{`${a.symbol} ${l.strike}${l.type === "call" ? "C" : "P"}`}</td>
                  <td className="py-0.5 text-right font-mono">{fmtUsd(l.price)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <dl className="mt-2 flex flex-wrap justify-between gap-x-4 gap-y-1">
            <div>
              <dt className="text-xs text-slate-500">Net credit</dt>
              <dd className="font-medium text-green-700">{fmtUsd(trade.credit * 100)}</dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Max loss</dt>
              <dd className="font-medium text-red-700">{fmtUsd(trade.maxLoss)}</dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Breakeven</dt>
              <dd className="font-medium">{trade.breakevens.map((b) => fmtUsd(b)).join(" and ")}</dd>
            </div>
          </dl>
          {!trade.liquid && (
            <p className="mt-1 text-xs text-amber-800">
              Liquidity not met or not verified (spread over 10%, open interest under 500, or no live quote).
            </p>
          )}
        </>
      )}
      {earnings && earnings <= chain.expiry && (
        <p className="mt-1 text-xs font-medium text-amber-800">
          Earnings on {longDate(new Date(`${earnings}T00:00:00`))} fall before this expiry.
        </p>
      )}
    </div>
  );
}
