import type { ReactNode } from "react";
import { createPortal } from "react-dom";

import { Button } from "./Button";

/** One centred column on the screen, so two page-level errors stack instead of covering each other. */
function screenSlot(): HTMLElement {
  const id = "screen-errors";
  let slot = document.getElementById(id);
  if (!slot) {
    slot = document.createElement("div");
    slot.id = id;
    slot.className = "pointer-events-none fixed inset-0 z-40 flex flex-col items-center justify-center gap-3 p-4";
    document.body.appendChild(slot);
  }
  return slot;
}

/** A failed load: what went wrong and, when it can help, a Retry button. */
export function ErrorState({ title, children, onRetry, page = false }: {
  title?: string;
  children: ReactNode;
  onRetry?: () => void;
  /** Show in the middle of the screen instead of where it is used. */
  page?: boolean;
}) {
  const box = (
    <div
      role="alert"
      className={`flex flex-col items-center gap-2 rounded-lg border border-gray-300 bg-white px-6 py-4 text-center text-sm text-gray-800 ${page ? "pointer-events-auto w-full max-w-md shadow-xl" : ""}`}
    >
      {title && <p className="text-base font-bold">{title}</p>}
      <p>{children}</p>
      {onRetry && (
        <Button variant="secondary" onClick={onRetry}>
          Retry
        </Button>
      )}
    </div>
  );
  return page ? createPortal(box, screenSlot()) : box;
}
