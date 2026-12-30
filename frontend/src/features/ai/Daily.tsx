import { Badge } from "../../components/ui";
import { fmtDay } from "../../utils";
import { LABELS, TAG_LABELS } from "./tones";
import type { AiChanges, AiEntry, AiOpinion } from "./types";

/** The parts of a review that only the daily list has. */

export function EntryBadge({ entry }: { entry: AiEntry }) {
  const enter = entry.timing === "enter_today";
  return <Badge tone={enter ? "blue" : "gray"}>{enter ? "Enter Today" : "Wait"}</Badge>;
}

/** What differs from the ticker's last review, for example "Support → Avoid". */
export function Changes({ changes, opinion }: { changes: AiChanges; opinion: AiOpinion }) {
  const { verdict_was: verdict, score_was: score, new_risks: added, cleared_risks: cleared } = changes;
  const names = (tags: string[]) => tags.map((tag) => TAG_LABELS[tag] ?? tag).join(", ");
  const parts = [
    verdict && verdict !== opinion.verdict && `${LABELS[verdict]} → ${LABELS[opinion.verdict]}`,
    score != null && opinion.score != null && score !== opinion.score && `Score ${score} → ${opinion.score}`,
    added.length > 0 && `New Risks: ${names(added)}`,
    cleared.length > 0 && `Cleared Risks: ${names(cleared)}`,
  ].filter(Boolean);
  if (parts.length === 0) return null;
  return (
    <span className="block text-xs text-gray-700">
      <span className="font-medium">Since {fmtDay(changes.since)}: </span>
      {parts.join(" · ")}
    </span>
  );
}
