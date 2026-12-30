import { useState } from "react";

import { useOptionChain } from "../../hooks/queries";
import type { BasePick, OptionChain } from "../../types";
import { fmtUsd, hasRealPrices } from "../../utils";
import { priceOf } from "../../utils/pickTrade";
import { Button } from "../ui";

type Leg = { action: "Sell" | "Buy"; type: "put" | "call"; strike: number };

/** The legs of the pick's contract; none for a pick without one. */
function legsOf(pick: BasePick): Leg[] {
  if (pick.spread) return pick.spread.legs;
  if (pick.side === "stock" || pick.strike === null) return [];
  const legs: Leg[] = [{ action: "Sell", type: pick.side, strike: pick.strike }];
  if (pick.long_strike) legs.push({ action: "Buy", type: pick.side, strike: pick.long_strike });
  return legs;
}

/** The whole trade's price now, in the same sense as the published one; null if a leg has none. */
function netNow(pick: BasePick, chain: OptionChain): number | null {
  const debit = pick.spread ? pick.spread.kind !== "iron_condor" : false;
  let net = 0;
  for (const leg of legsOf(pick)) {
    const price = priceOf(chain.strikes.find((s) => s.strike === leg.strike)?.[leg.type]);
    if (price === null) return null;
    net += (leg.action === "Sell") === debit ? -price : price;
  }
  return net;
}

const when = (value: string | number) =>
  new Date(value).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });

/** A button that loads the trade's latest price. Nothing is requested until it is pressed. */
export function CurrentPrice({ pick }: { pick: BasePick }) {
  const [asked, setAsked] = useState(false);
  const expiry = pick.spread?.expiry ?? pick.expiry;
  const chain = useOptionChain(asked ? pick.symbol : "", expiry ?? undefined);
  if (!expiry || legsOf(pick).length === 0) return null;

  const published = pick.spread ? pick.spread.net : pick.entry_price;
  const label = pick.spread && pick.spread.kind !== "iron_condor" ? "Cost" : "Credit";
  const data = hasRealPrices(chain.data) && chain.data.expiry === expiry ? chain.data : null;
  const now = data ? netNow(pick, data) : null;
  const change = now !== null && published ? Math.round(((now - published) / published) * 100) : null;

  return (
    <div className="mt-3 text-sm">
      {!asked ? (
        <Button size="sm" variant="secondary" onClick={() => setAsked(true)}>
          Check Current Price
        </Button>
      ) : chain.isLoading ? (
        <p className="text-gray-500">Loading the current price…</p>
      ) : now === null ? (
        <p className="text-gray-500">A current price is not available. Check your broker.</p>
      ) : (
        <p>
          {label} Now <span className="font-medium">{fmtUsd(now)}</span>
          {change !== null && ` (${change > 0 ? "+" : ""}${change}%)`}
          <span className="block text-xs text-gray-500">
            {data?.source === "saved" && data.as_of ? `Saved price as of ${when(data.as_of)}` : `As of ${when(chain.dataUpdatedAt)}`}
            {`. Published at ${fmtUsd(published)}.`}
          </span>
        </p>
      )}
    </div>
  );
}
