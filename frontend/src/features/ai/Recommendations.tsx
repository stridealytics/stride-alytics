import { Link } from "react-router-dom";

import { fmtDay } from "../../utils";
import { SLUGS } from "../../utils/ideaStrategies";
import { aiChoice, standing } from "./choice";
import type { AiOpinion, AiRules } from "./types";

/** Strategies with a guide page but no live trade. */
const GUIDE_SLUGS: Record<string, string> = {
  Butterfly: "butterfly",
  "Jade Lizard": "jade-lizard",
  "Poor Man's Covered Call": "poor-mans-covered-call",
};

/**
 * "Your Rules" (the app's formulas) beside "AI View" (the model's own choice). `live` replaces the
 * ranking saved with the review where the page already has today's.
 */
export function Recommendations({
  symbol,
  opinion,
  live,
  paused,
}: {
  symbol: string;
  opinion: AiOpinion;
  live?: AiRules;
  paused?: boolean;
}) {
  const rules = live ?? opinion.your_rules;
  if (!rules) {
    return (
      <p className="text-xs text-gray-500">
        {/* Missing: made before rules were saved. Null: they could not be worked out. */}
        {opinion.your_rules === null
          ? "No suggestion: the strategy ranking could not be worked out."
          : "Run the review again to see Your Rules and AI View."}
      </p>
    );
  }
  const isPaused = !!paused || rules.paused;
  const choice = aiChoice(opinion.suggestion, isPaused);
  const stands = choice ? standing(choice.strategy, rules) : "";
  return (
    <dl className="space-y-1">
      <div className="flex flex-wrap items-baseline gap-x-2">
        <dt className="w-20 flex-shrink-0 text-xs text-gray-500">Your Rules</dt>
        <dd className="font-medium">
          {isPaused ? (
            "Wait (New Trades Are Paused)"
          ) : rules.strategy ? (
            <>
              {rules.strategy} <span className="font-normal text-gray-500">· Conditions {rules.score}/100</span>
              <StrategyLink strategy={rules.strategy} symbol={symbol} />
            </>
          ) : (
            "No Ranking"
          )}
        </dd>
      </div>
      <div className="flex flex-wrap items-baseline gap-x-2">
        <dt className="w-20 flex-shrink-0 text-xs text-gray-500">AI View</dt>
        <dd className="font-medium text-violet-800">
          {/* Reviews made before the model was asked have no choice at all. */}
          {choice ? choice.strategy : opinion.suggestion === undefined ? "Run The Review Again" : "No Suggestion"}
          {stands && <span className="ml-2 text-xs font-normal text-gray-500">{stands}</span>}
          {choice && choice.strategy !== rules.strategy && (
            <StrategyLink strategy={choice.strategy} symbol={symbol} />
          )}
        </dd>
      </div>
    </dl>
  );
}

/** Why the model chose it, what would change its mind, and when. */
export function Why({ opinion, live, paused }: { opinion: AiOpinion; live?: AiRules; paused?: boolean }) {
  const rules = live ?? opinion.your_rules;
  if (!rules) return null;
  const choice = aiChoice(opinion.suggestion, !!paused || rules.paused);
  if (!choice) return null;
  const unscored = standing(choice.strategy, rules) === "Not In Your Ranking";
  const reviewed = opinion.your_rules?.as_of;
  return (
    <div className="space-y-1">
      {choice.reason && (
        <p>
          <span className="font-medium">Why: </span>
          {choice.reason}
        </p>
      )}
      {choice.change_my_view && (
        <p>
          <span className="font-medium">Change My View: </span>
          {choice.change_my_view}
        </p>
      )}
      {unscored && (
        <p className="text-xs text-amber-800">
          Not scored by your rules.
          {!SLUGS[choice.strategy] && " No strikes or live prices."}
        </p>
      )}
      {reviewed && <p className="text-xs text-gray-500">AI Reviewed {fmtDay(reviewed)}</p>}
    </div>
  );
}

function StrategyLink({ strategy, symbol }: { strategy: string; symbol: string }) {
  const live = SLUGS[strategy];
  const slug = live ?? GUIDE_SLUGS[strategy];
  if (!slug) return null;
  return (
    <Link
      to={live ? `/strategies/${slug}?symbol=${symbol}` : `/strategies/${slug}`}
      className="ml-2 text-xs font-normal text-indigo-600 hover:underline"
    >
      {live ? "See Live Trade" : "How It Works"}
    </Link>
  );
}
