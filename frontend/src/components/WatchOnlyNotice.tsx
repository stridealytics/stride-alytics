import { useId } from "react";

import { RuleTag, type BlockTag } from "./RuleTag";

/** A pick the market rules currently rule out: still shown, but not tradable (BR-117). */
export function WatchOnlyNotice({ reason, tags = [] }: {
  reason: string;
  tags?: BlockTag[];
}) {
  const id = useId();
  return (
    <div className="flex items-start justify-between gap-2 rounded border-l-4 border-amber-500 bg-amber-50 px-3 py-2 text-sm text-amber-900">
      <div className="min-w-0 flex-1">
        <div className="relative flex flex-wrap items-center gap-x-2 gap-y-1">
          <p className="font-semibold">Watch only · not tradable now</p>
          {tags.length > 0 && (
            <ul className="ml-auto flex flex-wrap justify-end gap-1">
              {tags.map((t) => (
                // The popover is placed against the first line, so a badge near the card's edge cannot push it off.
                <li key={t.label}>
                  <RuleTag tag={t} popover="bottom-full right-0 mb-1 max-w-full" />
                </li>
              ))}
            </ul>
          )}
        </div>
        <p className="text-xs">{reason}</p>
      </div>
      {/* Focus as well as hover, so it opens by keyboard and by tapping. */}
      <span className="group relative shrink-0">
        <button
          type="button"
          aria-label="More information"
          aria-describedby={id}
          className="flex h-5 w-5 items-center justify-center rounded-full border border-amber-700 font-serif text-xs font-bold italic focus:outline-none focus:ring-2 focus:ring-amber-500"
        >
          i
        </button>
        <span
          id={id}
          role="tooltip"
          className="invisible absolute bottom-full right-0 z-20 mb-1 w-64 space-y-1 rounded-md border border-gray-300 bg-white px-3 py-2 text-xs text-gray-800 shadow-lg group-focus-within:visible group-hover:visible"
        >
          <span className="block">
            SPY is below its 200-day average, or was recently, so new trades are limited.
          </span>
          <span className="block">You can still follow this idea, but the app will not let you record it as a new trade.</span>
          <span className="block">The limit is lifted once SPY closes above that average three days in a row.</span>
        </span>
      </span>
    </div>
  );
}
