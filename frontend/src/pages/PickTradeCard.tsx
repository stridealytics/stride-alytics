import { PickLegs } from "../components/PickLegs";
import { SpreadSummary } from "../components/SpreadSummary";
import { WatchOnlyNotice } from "../components/WatchOnlyNotice";
import { Card } from "../components/ui";
import { ErrorState } from "../components/ui/ErrorState";
import { useOptionChain, usePicks } from "../hooks/queries";
import type { WeeklyPick } from "../types";
import { fmtUsd, hasRealPrices } from "../utils";
import { Spinner } from "../components/ui/Spinner";

/** The guide strategy with the values of one weekly pick. */
export function PickTradeCard({ slug, pickId }: { slug: string; pickId: string }) {
  const picks = usePicks();
  const pick = picks.data?.data.find((p) => p.id === pickId);

  if (pick) return <PickTrade slug={slug} pick={pick} />;
  if (picks.isLoading) return <Spinner label="Loading your pick…" />;
  if (picks.isError) return <ErrorState onRetry={() => void picks.refetch()}>Could not load the picks.</ErrorState>;
  return (
    <Card title="Your pick">
      <p className="text-sm text-gray-600">
        This pick is no longer in the latest weekly list.
      </p>
    </Card>
  );
}

function PickTrade({ slug, pick }: { slug: string; pick: WeeklyPick }) {
  const hasContract = pick.side !== "stock" && pick.strike !== null && !!pick.expiry;
  const chain = useOptionChain(hasContract ? pick.symbol : "", pick.expiry ?? undefined);
  // Synthetic chains are placeholder data and must never be shown as trade values.
  const live = hasRealPrices(chain.data) ? chain.data : null;
  const price = live?.spot ?? pick.underlying_price;

  return (
    <Card
      title={`Your pick — ${pick.symbol}${price != null ? ` @ ${fmtUsd(price)}` : ""}`}
      subtitle={hasContract ? `Expires ${pick.expiry}` : undefined}
    >
      {pick.spread ? (
        <SpreadSummary spread={pick.spread} />
      ) : !hasContract ? (
        <p className="text-sm text-gray-600">
          No contract was chosen for this pick, so there are no trade values. {pick.contract_note}
        </p>
      ) : (
        <div className="space-y-3 text-sm">
          <p className="text-gray-700">
            Weekly pick: sell the {pick.strike} {pick.side}
            {pick.long_strike ? ` and buy the ${pick.long_strike} ${pick.side}` : ""} for a {fmtUsd(pick.entry_price)}{" "}
            {pick.long_strike ? "net credit" : "credit"} per share
            {pick.generated_at && `, quoted ${new Date(pick.generated_at).toLocaleDateString()}`}.
          </p>
          <PickLegs slug={slug} pick={pick} />
          <p className="text-xs text-gray-500">
            Per one contract of each leg, before fees. {pick.long_strike ? `The pick chooses both ${pick.side} strikes` : `The pick chooses only the short ${pick.side}`}; other legs are
            filled in like the example. Check the gate before trading.
          </p>
        </div>
      )}
      {pick.blocked_reason && (
        <div className="mt-3">
          <WatchOnlyNotice reason={pick.blocked_reason} tags={pick.blocked_tags} />
        </div>
      )}
    </Card>
  );
}
