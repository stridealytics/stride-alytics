/** Loading indicator. The label is read by screen readers and not shown. */
export function Spinner({ label = "Loading…", page = false }: { label?: string; page?: boolean }) {
  return (
    <div
      role="status"
      className={
        page
          ? "pointer-events-none fixed inset-0 z-30 flex items-center justify-center"
          : "flex justify-center p-4"
      }
    >
      <span
        aria-hidden="true"
        className={`animate-spin rounded-full border-indigo-600 border-t-transparent ${page ? "h-12 w-12 border-4" : "h-6 w-6 border-2"}`}
      />
      <span className="sr-only">{label}</span>
    </div>
  );
}
