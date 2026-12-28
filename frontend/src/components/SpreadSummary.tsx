import type { PickSpread } from "../types";
import { fmtUsd } from "../utils";

const NAMES: Record<PickSpread["kind"], string> = {
  iron_condor: "Iron Condor",
  bull_call_debit: "Bull Call Debit Spread",
  bear_put_debit: "Bear Put Debit Spread",
};

/** Dollars for one contract of each leg, from a per-share amount. */
const perContract = (perShare: number) => fmtUsd(perShare * 100);

/** The legs, risk and exit levels of a pick's iron condor or debit spread, as quoted when chosen. */
export function SpreadSummary({ spread }: { spread: PickSpread }) {
  const condor = spread.kind === "iron_condor";
  return (
    <div className="space-y-2 text-sm">
      <p className="font-semibold">
        {NAMES[spread.kind]} <span className="text-xs font-normal text-gray-500">Expires {spread.expiry}</span>
      </p>
      <table className="w-full text-left">
        <thead className="text-xs text-gray-500">
          <tr>
            <th className="font-normal">Action</th>
            <th className="font-normal">Contract</th>
            <th className="text-right font-normal">Price when chosen</th>
          </tr>
        </thead>
        <tbody>
          {spread.legs.map((l) => (
            <tr key={`${l.action}-${l.type}-${l.strike}`}>
              <td>{l.action}</td>
              <td>
                {l.strike}
                {l.type === "call" ? "C" : "P"}
              </td>
              <td className="text-right">{fmtUsd(l.price)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-gray-700">
        {condor ? "Net credit" : "Net cost"} {perContract(spread.net)} · Max profit {perContract(spread.max_profit)} ·
        Max loss {perContract(spread.max_loss)}
      </p>
      <ul className="text-xs text-gray-600">
        {condor ? (
          <>
            <li>Take profit: buy back at {fmtUsd(spread.targets[0])} per share (50% of the credit).</li>
            <li>Stop: buy back at {fmtUsd(spread.stop)} (loss equal to the credit).</li>
          </>
        ) : (
          <>
            <li>Target 1: sell at {fmtUsd(spread.targets[0])} per share (+50% of max profit).</li>
            <li>Target 2: sell at {fmtUsd(spread.targets[1])} (+75% of max profit).</li>
            <li>Stop: sell at {fmtUsd(spread.stop)} (half of the cost lost).</li>
          </>
        )}
        <li>Close at 21 days to expiry. Amounts are per one contract of each leg, before fees.</li>
      </ul>
    </div>
  );
}
