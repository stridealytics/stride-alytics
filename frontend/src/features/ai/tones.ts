import type { AiVerdict } from "./types";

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
