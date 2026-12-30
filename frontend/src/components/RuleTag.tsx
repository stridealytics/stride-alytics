import { useId } from "react";

export interface BlockTag {
  label: string;
  banned: boolean;
  rule?: string;
}

/** A short label for what rules a pick out; its rule opens on hover, focus or tap. */
export function RuleTag({ tag, popover }: {
  tag: BlockTag;
  /** Where the rule opens, against the nearest positioned parent. */
  popover: string;
}) {
  const id = useId();
  return (
    <span className="group">
      <button
        type="button"
        aria-describedby={tag.rule ? id : undefined}
        className={`cursor-help whitespace-nowrap rounded-full border px-2 py-0.5 text-xs font-medium focus:outline-none focus:ring-2 focus:ring-amber-500 ${tag.banned ? "border-red-300 bg-red-100 text-red-800" : "border-gray-300 bg-white text-gray-700"}`}
      >
        {tag.label}
      </button>
      {tag.rule && (
        <span
          id={id}
          role="tooltip"
          className={`invisible absolute z-20 w-64 rounded-md border border-gray-300 bg-white px-3 py-2 text-left text-xs font-normal text-gray-800 shadow-lg group-focus-within:visible group-hover:visible ${popover}`}
        >
          {tag.rule}
        </span>
      )}
    </span>
  );
}
