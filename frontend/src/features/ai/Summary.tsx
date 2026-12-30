import { TONES } from "./tones";
import type { AiVerdict } from "./types";

const BOXES: Record<(typeof TONES)[AiVerdict], string> = {
  green: "border-green-500 bg-green-50",
  yellow: "border-yellow-500 bg-yellow-50",
  red: "border-red-500 bg-red-50",
};

/** The AI's recommendation in a box of its verdict's colour, so it is not lost among the details. */
export function Summary({ verdict, text }: { verdict: AiVerdict; text: string }) {
  return (
    <span className={`block rounded-r border-l-4 px-3 py-2 font-medium text-gray-900 ${BOXES[TONES[verdict]]}`}>
      {text}
    </span>
  );
}
