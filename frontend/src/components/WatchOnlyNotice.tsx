import { useId } from "react";

/** A pick the market rules currently rule out: still shown, but not tradable (BR-117). */
export function WatchOnlyNotice({ reason, tags = [] }: {
  reason: string;
  tags?: { label: string; banned: boolean; rule?: string }[];
}) {
  const id = useId();
  return (
    <div className="flex items-start justify-between gap-2 rounded border-l-4 border-amber-500 bg-amber-50 px-3 py-2 text-sm text-amber-900">
      <div>
        <div className="relative flex flex-wrap items-center gap-x-2 gap-y-1">
          <p className="font-semibold">Watch only · not tradable now</p>
          {tags.length > 0 && (
            <ul className="flex flex-wrap gap-1">
              {tags.map((t, i) => (
                // The popover is placed against the first line, so a badge near the card's edge cannot push it off.
                <li key={t.label} className="group">
                  <button
                    type="button"
                    aria-describedby={t.rule ? `${id}-${i}` : undefined}
                    className={`cursor-help rounded-full border px-2 py-0.5 text-xs font-medium focus:outline-none focus:ring-2 focus:ring-amber-500 ${t.banned ? "border-red-300 bg-red-100 text-red-800" : "border-gray-300 bg-white text-gray-700"}`}
                  >
                    {t.label}
                  </button>
                  {t.rule && (
                    <span
                      id={`${id}-${i}`}
                      role="tooltip"
                      className="invisible absolute bottom-full left-0 z-20 mb-1 w-64 max-w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-xs text-gray-800 shadow-lg group-focus-within:visible group-hover:visible"
                    >
                      {t.rule}
                    </span>
                  )}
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
