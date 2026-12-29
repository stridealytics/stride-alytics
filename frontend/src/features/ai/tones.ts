import type { AiOpinion, AiVerdict } from "./types";

export const TONES: Record<AiVerdict, "green" | "yellow" | "red"> = {
  support: "green",
  caution: "yellow",
  avoid: "red",
};

export const LABELS: Record<AiVerdict, string> = {
  support: "Support",
  caution: "Caution",
  avoid: "Avoid",
};

/** A pick with no contract has no trade to judge, so it is not shown as a verdict. */
export const verdictBadge = (opinion: AiOpinion, verdict: AiVerdict) =>
  opinion.has_contract === false
    ? ({ tone: "gray", label: "No Trade To Review" } as const)
    : { tone: TONES[verdict], label: LABELS[verdict] };
