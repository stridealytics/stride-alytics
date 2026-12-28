import { useOptionChain } from "../hooks/queries";
import type { WeeklyPick } from "../types";
import { buildPickTrade, fmtUsd, hasRealPrices, savedPriceNote } from "../utils";
import { Spinner } from "./ui/Spinner";

/** One strategy's legs and totals around a weekly pick's short strike, at current prices. */
export function PickLegs({ slug, pick }: { slug: string; pick: WeeklyPick }) {
  const chain = useOptionChain(pick.symbol, pick.expiry ?? undefined);
  // Synthetic chains are placeholder data and must never be shown as trade values.
  const trade = hasRealPrices(chain.data) ? buildPickTrade(slug, pick, chain.data) : null;
  const saved = savedPriceNote(chain.data);

  if (chain.isLoading) return <Spinner label="Loading current prices…" />;
  if (!trade) {
    return <p className="text-gray-500">Prices for every leg of this strategy are not available right now.</p>;
  }
  return (
    <>
      {saved && <p className="text-xs font-medium text-amber-800">{saved}</p>}
      <table className="w-full">
        <thead className="text-xs uppercase text-gray-500">
          <tr>
            <th className="py-1 text-left">Action</th>
            <th className="py-1 text-left">Contract</th>
            <th className="py-1 text-right">{saved ? "Last price" : "Price now"}</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {trade.legs.map((l) => (
            <tr key={`${l.action}-${l.type}-${l.strike}`}>
              <td className={l.action === "Sell" ? "py-1 text-green-700" : "py-1 text-gray-500"}>{l.action}</td>
              <td className="py-1 font-mono">{`${pick.symbol} ${l.strike}${l.type === "call" ? "C" : "P"}`}</td>
              <td className="py-1 text-right font-mono">{fmtUsd(l.price)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <dl className="grid grid-cols-2 sm:grid-cols-4 gap-2">
        <div>
          <dt className="text-xs text-gray-500">Net credit</dt>
          <dd className="font-medium">{fmtUsd(trade.credit * 100)}</dd>
        </div>
        <div>
          <dt className="text-xs text-gray-500">Max profit</dt>
          <dd className="font-medium text-green-700">{fmtUsd(trade.maxProfit)}</dd>
        </div>
        <div>
          <dt className="text-xs text-gray-500">Max loss</dt>
          <dd className="font-medium text-red-700">{fmtUsd(trade.maxLoss)}</dd>
        </div>
        <div>
          <dt className="text-xs text-gray-500">Breakeven</dt>
          <dd className="font-medium">{trade.breakevens.map((b) => fmtUsd(b)).join(" and ")}</dd>
        </div>
      </dl>
    </>
  );
}
