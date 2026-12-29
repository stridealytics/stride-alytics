import type { AiRules, AiSuggestion } from "./types";

export const WAIT = "Wait";

/** What the AI view line shows. Paused trades are "Wait", whatever the model said earlier. */
export function aiChoice(suggestion: AiSuggestion | null | undefined, paused: boolean): AiSuggestion | null {
  if (!paused) return suggestion ?? null;
  return suggestion?.strategy === WAIT ? suggestion : { strategy: WAIT, reason: "", change_my_view: "" };
}

/** How the AI's choice stands against the formula ranking; "" when there is nothing to compare. */
export function standing(strategy: string, rules: AiRules | null | undefined): string {
  if (!rules || strategy === WAIT) return "";
  if (strategy === rules.strategy) return "Agrees";
  return rules.ranked.some((r) => r.strategy === strategy) ? "Differs" : "Not In Your Ranking";
}
