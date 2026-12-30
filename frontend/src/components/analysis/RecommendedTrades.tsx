import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { useOptionChain, usePicks, useDailyPicks } from "../../hooks/queries";
import type { OptionChain, StrategySetup, TickerAnalysis, WeeklyPick, BasePick, DailyPick, PickList } from "../../types";
import {
  buildIdeaTrade,
  fmtUsd,
  hasRealPrices,
  nearbyExpiries,
  planExpiry,
  priceSourceNote,
  savedPriceNote,
  splitStrategies,
} from "../../utils";
import { SLUGS } from "../../utils/ideaStrategies";
import { overallScore, tradeScore } from "../../utils/rankTrades";
import { PickLegs } from "../PickLegs";
import { SpreadSummary } from "../SpreadSummary";
import { WatchOnlyNotice } from "../WatchOnlyNotice";
import { Spinner } from "../ui/Spinner";

const longDate = (d: Date) => d.toLocaleDateString("en-US", { dateStyle: "medium" });

/**
 * A real example trade, with its dates, for each recommended strategy. With `only`, just that
 * strategy's trade, and `fallback` with the reason when none can be built.
 */
export function RecommendedTrades({
  a,
  only,
  fallback,
}: {
  a: TickerAnalysis;
  only?: string;
  fallback?: (reason: string) => ReactNode;
}) {
  const ideas = a.recommendations;
  const setup = ideas[0]?.setup;
  const ranked = ideas.map((i) => i.strategy);
  const pick = usePicks().data?.data.find((p) => p.symbol === a.symbol);
  const dailyPick = useDailyPicks().data?.data.find((p) => p.symbol === a.symbol);
  const picked = pick ? splitStrategies(pick.rationale).parts.map((p) => p.slug) : [];
  const inPick = (name: string) => picked.includes(SLUGS[name]);
  // Strategies already shown with the pick's contract are not repeated.
  const names = only
    ? [only]
    : [...ranked, ...Object.keys(SLUGS).filter((name) => !ranked.includes(name))].filter(
        (name) => !(pick && hasContract(pick) && inPick(name)),
      );
  // The first request lists the expiries; the second loads the one inside the layer's window.
  const listing = useOptionChain(setup ? a.symbol : "");
  const earningsDate = a.catalysts.find((c) => c.kind === "earnings")?.event_date;
  // Short-term weeklies are never offered in a downtrend (BR-114 needs 30–45 days).
  const plan = setup
    ? planExpiry(
        listing.data?.expiries ?? [],
        setup.target_dte_min,
        setup.target_dte_max,
        earningsDate,
        a.regime.market_mode !== "downtrend",
      )
    : null;
  const expiry = plan?.expiry ?? null;
  const chain = useOptionChain(expiry ? a.symbol : "", expiry ?? undefined);

  // Other expiries, tried by a card only when the usual one has no liquid contracts.
  const alternates = expiry
    ? nearbyExpiries(listing.data?.expiries ?? [], expiry, setup?.target_dte_max ?? 0, earningsDate)
    : [];

  // Nothing liquid at the usual expiry: look at the nearest others before giving up.
  const delta = { min: setup?.target_delta_min ?? 0, max: setup?.target_delta_max ?? 0 };
  const usualTrades = names.map((name) =>
    hasRealPrices(chain.data) ? buildIdeaTrade(name, chain.data, delta) : null,
  );
  const needMore = hasRealPrices(chain.data) && usualTrades.some((t) => !t || !t.liquid);
  const first = useOptionChain(needMore && !plan?.shortTerm && alternates[0] ? a.symbol : "", alternates[0]);
  const second = useOptionChain(needMore && !plan?.shortTerm && alternates[1] ? a.symbol : "", alternates[1]);

  const loading = !!setup && (listing.isLoading || chain.isLoading);
  let message: string | null = null;
  if (!setup) message = a.recommendations_reason ?? "No strategy is recommended right now.";
  else if (loading) message = null;
  else if (listing.isError || chain.isError) message = "Could not load the option chain. Try refreshing.";
  else if (!hasRealPrices(listing.data)) message = "Live option prices are not available right now.";
  else if (!expiry) message = plan?.note ?? `No expiry is listed ${setup.target_dte_min}–${setup.target_dte_max} days out.`;
  else if (!hasRealPrices(chain.data)) message = "Live option prices are not available right now.";

  const cards = chain.data
    ? names.map((name, i) => buildCard(a, name, chain.data!, usualTrades[i], [first.data, second.data], delta))
    : [];
  // Best first; cards with no score keep their order at the end.
  cards.sort((x, y) => (y.overall ?? -1) - (x.overall ?? -1));
  const scored = cards.filter((c) => c.overall !== null).length;

  if (only && fallback && !loading) {
    const reason =
      message ??
      (cards[0] && !cards[0].trade ? `No usable ${only} contracts for ${a.symbol} right now.` : null);
    if (reason) return <>{fallback(reason)}</>;
  }

  return (
    <section className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm tabular-nums shadow-sm">
      <h2 className="mb-2 text-base font-semibold">{only ? `Live Trade: ${a.symbol}` : "Recommended Strategies"}</h2>
      {a.gate.entry_status === "paused" && (
        <p className="mb-2 rounded border border-red-200 bg-red-50 px-2 py-1 text-xs text-red-800">
          New trades are paused. These examples are for review only.
        </p>
      )}
      {dailyPick && !only && <PickSummary pick={dailyPick} list="daily" />}
      {pick && !only && <PickSummary pick={pick} list="weekly" />}
      {loading ? (
        <Spinner label="Loading live contracts…" />
      ) : message || !chain.data ? (
        <p className="text-slate-600">{message}</p>
      ) : (
        <>
        {plan?.note && (
          <p className="mb-2 rounded border border-amber-200 bg-amber-50 px-2 py-1 text-xs text-amber-900">{plan.note}</p>
        )}
        {savedPriceNote(chain.data) ? (
          <p className="mb-2 text-xs font-medium text-amber-800">{savedPriceNote(chain.data)}</p>
        ) : (
          <p className="mb-2 text-xs text-slate-500">{priceSourceNote(chain.dataUpdatedAt)}</p>
        )}
        <div className="grid gap-3 grid-cols-[repeat(auto-fit,minmax(min(16rem,100%),1fr))]">
          {cards.map((card, i) => (
            <IdeaTrade
              key={card.name}
              a={a}
              card={card}
              position={only || card.overall === null ? null : `#${i + 1} of ${scored}`}
              ranked={ranked.includes(card.name)}
              inPick={inPick(card.name)}
              setup={setup!}
              usualChain={chain.data!}
              pricedAt={chain.dataUpdatedAt}
              shortTerm={plan?.shortTerm ?? false}
            />
          ))}
        </div>
        {!only && scored > 0 && (
          <p className="mt-2 text-xs text-slate-500">
            Rank compares fit, not the chance of profit. Overall is 60% conditions (trend, market, option premium,
            strength against SPY, momentum, company financials) and 40% this trade (credit against max loss,
            liquidity, breakeven distance, support and resistance).
          </p>
        )}
        </>
      )}
      {((!message && chain.data) || (!only && pick && hasContract(pick))) && (
        <p className="mt-3 text-xs text-slate-500">
          Per one contract of each leg, before fees. Bought legs are about $5 further out; a call pick names its own. Check the gate before trading.
        </p>
      )}
    </section>
  );
}

const hasContract = (pick: BasePick) => pick.side !== "stock" && pick.strike !== null && !!pick.expiry;

/** What a weekly or daily pick says for the ticker, with its own contract and dates. */
function PickSummary({ pick, list }: { pick: WeeklyPick | DailyPick; list: PickList }) {
  return (
    <div className="mb-3 rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-2">
      {pick.blocked_reason && (
        <div className="mb-2">
          <WatchOnlyNotice reason={pick.blocked_reason} tags={pick.blocked_tags} />
        </div>
      )}
      <p className="font-semibold">
        {list === "daily" ? "Daily pick" : "Weekly pick"}:{" "}
        {splitStrategies(pick.rationale).parts.map((p) => p.name).join(" / ")}
      </p>
      <p className="text-xs text-slate-600">
        {hasContract(pick)
          ? pick.long_strike
            ? `Sell the ${pick.strike} ${pick.side} and buy the ${pick.long_strike} ${pick.side}, expiring ${longDate(new Date(`${pick.expiry}T00:00:00`))}, for a ${fmtUsd(pick.entry_price)} net credit per share`
            : `Sell the ${pick.strike} ${pick.side} expiring ${longDate(new Date(`${pick.expiry}T00:00:00`))} for ${fmtUsd(pick.entry_price)} per share`
          : pick.spread
            ? "Spread chosen"
            : `No contract chosen. ${pick.contract_note ?? ""}`}
        {"week_of" in pick
          ? ` · Week of ${longDate(new Date(`${pick.week_of}T00:00:00`))}`
          : ` · For ${longDate(new Date(`${pick.pick_date}T00:00:00`))}`}
      </p>
      {pick.spread && (
        <div className="mt-2 rounded-lg border border-slate-200 bg-white px-3 py-2">
          <SpreadSummary spread={pick.spread} />
        </div>
      )}
      {hasContract(pick) &&
        splitStrategies(pick.rationale).parts.map(
          ({ name, slug }) =>
            slug && (
              <div key={name} className="mt-2 rounded-lg border border-slate-200 bg-white px-3 py-2">
                <p className="mb-1">
                  <Link
                    to={`/strategies/${slug}?pick=${encodeURIComponent(pick.id)}${list === "daily" ? "&list=daily" : ""}`}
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
    </div>
  );
}

interface Card {
  name: string;
  chain: OptionChain;
  trade: ReturnType<typeof buildIdeaTrade>;
  usedAnother: boolean;
  exDividend: string | undefined;
  dividendInside: boolean;
  assignmentLikely: boolean;
  /** Null when the strategy is not ranked or has no trade to show. */
  conditions: number | null;
  tradeFit: number | null;
  overall: number | null;
}

/** The trade one card shows, with its scores. */
function buildCard(
  a: TickerAnalysis,
  name: string,
  usualChain: OptionChain,
  usualTrade: ReturnType<typeof buildIdeaTrade>,
  others: (OptionChain | undefined)[],
  delta: { min: number; max: number },
): Card {
  const better =
    usualTrade && usualTrade.liquid
      ? undefined
      : others.find((c) => hasRealPrices(c) && buildIdeaTrade(name, c, delta)?.liquid);
  const chain = better ?? usualChain;
  const trade = better ? buildIdeaTrade(name, better, delta) : usualTrade;
  const exDividend = a.catalysts.find((c) => c.kind === "ex_dividend")?.event_date;
  // A sold call can be assigned early around the ex-dividend date, when it is in the money.
  const soldCalls = trade?.legs.filter((l) => l.action === "Sell" && l.type === "call") ?? [];
  const dividendInside = !!exDividend && exDividend <= chain.expiry && soldCalls.length > 0;
  const assignmentLikely = dividendInside && soldCalls.some((l) => l.strike < chain.spot);
  const conditions = a.recommendations.find((i) => i.strategy === name)?.match_score ?? null;
  const tradeFit =
    trade && !assignmentLikely
      ? tradeScore(trade, {
          spot: chain.spot,
          dte: chain.dte,
          realizedVol: a.technicals.realized_vol_30d,
          support: a.technicals.support,
          resistance: a.technicals.resistance,
        })
      : null;
  const overall = conditions === null || tradeFit === null ? null : overallScore(conditions, tradeFit);
  return {
    name, chain, trade, usedAnother: !!better, exDividend, dividendInside, assignmentLikely,
    conditions, tradeFit, overall,
  };
}

/** Colour and word for an overall score, so it is not read by colour alone. A ranking aid, not a trading rule. */
function scoreBand(score: number) {
  if (score >= 70) return { word: "Strong", tone: "bg-green-100 text-green-800" };
  if (score >= 50) return { word: "Fair", tone: "bg-amber-100 text-amber-900" };
  return { word: "Weak", tone: "bg-red-100 text-red-800" };
}

function IdeaTrade({ a, card, position, ranked, inPick, setup, usualChain, pricedAt, shortTerm }: {
  inPick: boolean;
  a: TickerAnalysis;
  card: Card;
  position: string | null;
  ranked: boolean;
  setup: StrategySetup;
  usualChain: OptionChain;
  pricedAt: number;
  shortTerm: boolean;
}) {
  const { name, chain, trade, usedAnother, exDividend, dividendInside, assignmentLikely } = card;
  const { target_delta_min: min, target_delta_max: max } = setup;
  const problems = trade?.checks.filter((c) => c.issues.length > 0) ?? [];
  const earnings = a.catalysts.find((c) => c.kind === "earnings")?.event_date;
  // Scores are hidden while new trades are paused.
  const scoreShown = card.overall !== null && a.gate.entry_status !== "paused";

  const score = scoreShown ? Math.round(card.overall!) : null;
  const band = score === null ? null : scoreBand(score);
  // The note above the cards dates the usual chain; a card repeats it only when its prices differ.
  const otherPrices =
    chain.source !== usualChain.source || (chain.source === "saved" && chain.as_of !== usualChain.as_of);

  return (
    <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
      {/* Name and overall score first; rank and the two parts of the score under them. */}
      <div className="flex items-baseline justify-between gap-3">
        <p className="font-semibold">
          <Link to={`/strategies/${SLUGS[name]}?symbol=${a.symbol}`} className="text-indigo-600 hover:underline">
            {name}
          </Link>
        </p>
        {band && (
          <p className={`whitespace-nowrap rounded-full px-2 py-0.5 text-xs ${band.tone}`}>
            Overall <span className="text-base font-bold">{score}</span>/100 · {band.word}
          </p>
        )}
      </div>
      {(position || shortTerm || scoreShown) && (
        <p className="mb-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
          {position && <span className="rounded bg-indigo-100 px-1.5 py-0.5 font-medium text-indigo-800">{position}</span>}
          {shortTerm && (
            <span className="rounded-full border border-amber-300 bg-amber-100 px-2 py-0.5 font-medium text-amber-900">
              Short-Term
            </span>
          )}
          {scoreShown && (
            <span className="text-slate-500">
              Conditions {Math.round(card.conditions!)} · Trade {Math.round(card.tradeFit!)}
            </span>
          )}
        </p>
      )}
      {inPick && <p className="text-xs font-medium text-indigo-700">In this week's pick.</p>}
      {!ranked && <p className="text-xs text-slate-500">Not ranked for this ticker.</p>}
      <p className="whitespace-nowrap text-xs text-slate-500">
        Exp {longDate(new Date(`${chain.expiry}T00:00:00`))} ({chain.dte}d) · {a.symbol} {fmtUsd(chain.spot)}
      </p>
      {usedAnother && (
        <p className="text-xs text-slate-500">
          Nearest expiry with liquid contracts. {longDate(new Date(`${usualChain.expiry}T00:00:00`))} had none.
        </p>
      )}
      {assignmentLikely ? (
        <p className="mt-1 text-slate-600">
          Not shown: the sold call is in the money and {a.symbol} goes ex-dividend on{" "}
          {longDate(new Date(`${exDividend}T00:00:00`))}, before this expiry, so early assignment is likely.
        </p>
      ) : !trade ? (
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
          {problems.length > 0 && (
            <div className="mt-1 text-xs text-amber-800">
              <p className="font-medium">Liquidity is below your limits:</p>
              <ul className="list-disc pl-4">
                {problems.map((c) => (
                  <li key={c.label}>
                    {c.label} ({c.role}): {c.issues.join("; ")}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {trade.closed && (
            <p className="mt-1 text-xs text-slate-500">
              The market is closed, so some bids and asks are empty. Prices shown are the last trades.
            </p>
          )}
        </>
      )}
      {dividendInside && !assignmentLikely && (
        <p className="mt-1 text-xs font-medium text-amber-800">
          Ex-dividend on {longDate(new Date(`${exDividend}T00:00:00`))} falls before this expiry. A sold call can be
          assigned early if it is in the money.
        </p>
      )}
      {earnings && earnings <= chain.expiry && (
        <p className="mt-1 text-xs font-medium text-amber-800">
          Earnings on {longDate(new Date(`${earnings}T00:00:00`))} fall before this expiry.
        </p>
      )}
      {otherPrices && (
        <p className="mt-1 text-xs font-medium text-amber-800">
          {savedPriceNote(chain) ?? priceSourceNote(pricedAt)}
        </p>
      )}
    </div>
  );
}
