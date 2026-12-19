export * from "./formatters";
export * from "./pickTrade";
export * from "./settingsForm";
export * from "./severity";

export function pickBadgeTone(confidence: number): "green" | "yellow" | "gray" {
  if (confidence >= 0.8) return "green";
  if (confidence >= 0.65) return "yellow";
  return "gray";
}
