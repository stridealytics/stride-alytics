const OPEN_MINUTES = 9 * 60 + 30;
const CLOSE_MINUTES = 16 * 60;

/** Regular US session, Mon-Fri 9:30-16:00 Eastern. Holidays are not modelled; polling then just repeats. */
export function isUsMarketOpen(now: Date = new Date()): boolean {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York",
    weekday: "short",
    hour: "numeric",
    minute: "numeric",
    hourCycle: "h23",
  }).formatToParts(now);
  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? "";
  if (get("weekday") === "Sat" || get("weekday") === "Sun") return false;
  const minutes = Number(get("hour")) * 60 + Number(get("minute"));
  return minutes >= OPEN_MINUTES && minutes < CLOSE_MINUTES;
}

export interface QuoteBadge {
  label: "Latest price" | "Stale price";
  /** Eastern date and time the price was last fetched, e.g. "Dec 22, 10:42 AM". */
  time: string;
  /** The session is closed, so this is the last price of the day. */
  closed: boolean;
  tone: "green" | "slate" | "amber";
}

/** Badge for a header price: a failed refresh is Stale; otherwise tone follows the session. */
export function quoteBadge(updatedAt: number, stale: boolean, open: boolean): QuoteBadge {
  const time = new Date(updatedAt).toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZone: "America/New_York",
  });
  if (stale) return { label: "Stale price", time, closed: !open, tone: "amber" };
  return { label: "Latest price", time, closed: !open, tone: open ? "green" : "slate" };
}
