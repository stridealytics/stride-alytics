"""
AI opinion on the top 10 weekly picks. Runs after generate_picks in .github/workflows/weekly.yml.

Advisory only: it reads ``weekly_picks`` and writes ``ai_reviews``. Without GEMINI_API_KEY it does
nothing. The ten are those with a contract. One this job already reviewed for the week is
skipped unless its contract has changed, so the Saturday rerun covers what failed or is new.

``--daily`` reviews today's daily picks instead (.github/workflows/daily-picks.yml), in
``daily_ai_reviews``.
"""

import os
import sys
import uuid
from collections.abc import Callable
from datetime import date, timedelta

import httpx
from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "backend"))
import generate_daily_picks as daily_job  # noqa: E402
from app.ai import data as ai_data  # noqa: E402
from app.ai import rules as ai  # noqa: E402
from app.ai import service as ai_review  # noqa: E402
from app.ai import trade  # noqa: E402
from app.ai.llm import DEFAULT_MODEL, GeminiLLM  # noqa: E402
from app.domain.ev import rank_picks  # noqa: E402

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
PAUSE_SECONDS = float(os.getenv("AI_PAUSE_SECONDS") or "6")  # free-tier rate limit
NUMERIC = (
    "strike",
    "long_strike",
    "entry_price",
    "target_price",
    "stop_loss",
    "underlying_price",
    "delta",
    "confidence",
    "price_change_pct",
    "iv_change",
)


class Store:
    """The Supabase tables this job uses (service-role key)."""

    def __init__(self, client: httpx.Client, daily: bool = False):
        self.client = client
        self.daily = daily
        self.table = "daily_ai_reviews" if daily else "ai_reviews"
        self.period = "pick_date" if daily else "week_of"

    def _request(self, method: str, table: str, **kwargs):
        headers = {"apikey": SUPABASE_KEY or "", "Authorization": f"Bearer {SUPABASE_KEY}"}
        resp = self.client.request(
            method, f"{SUPABASE_URL}/rest/v1/{table}", headers=headers, **kwargs
        )
        resp.raise_for_status()
        return resp.json() if method == "GET" else None

    def top_picks(self) -> tuple[list[dict], str | None]:
        """The latest week's (or day's) first ten picks with a contract, in their page's order."""
        source = "daily_picks" if self.daily else "weekly_picks"
        newest = self._request(
            "GET",
            source,
            params={"select": self.period, "order": f"{self.period}.desc", "limit": 1},
        )
        if not newest:
            return [], None
        week = newest[0][self.period]
        rows = self._request(
            "GET",
            source,
            params={
                "select": "*",
                self.period: f"eq.{week}",
                "order": "daily_rank.asc" if self.daily else "confidence.desc,symbol.asc",
                "limit": 50,
            },
        )
        for row in rows:
            for name in NUMERIC:
                if row.get(name) is not None:
                    row[name] = float(row[name])
        ordered = rows if self.daily else rank_picks(rows)
        return [p for p in ordered if trade.has_contract(p)][: ai.TOP_N], week

    def reviews(self, week: str) -> list[dict]:
        """This job's successful reviews and comparisons of the week, oldest first."""
        return self._request(
            "GET",
            self.table,
            params={
                "select": "kind,symbol,input,output",
                self.period: f"eq.{week}",
                "source": "eq.auto",
                "output": "not.is.null",
                "order": "created_at.asc",
            },
        )

    def earlier(self, day: str) -> tuple[dict[str, dict], dict | None]:
        """Each ticker's newest successful daily review from the two weeks before ``day``, and
        the newest comparison."""
        since = (date.fromisoformat(day) - timedelta(days=14)).isoformat()
        rows = self._request(
            "GET",
            self.table,
            params={
                "select": "kind,symbol,pick_date,model,prompt_version,input,output",
                "and": f"(pick_date.lt.{day},pick_date.gte.{since})",
                "output": "not.is.null",
                "order": "pick_date.asc,created_at.asc",
            },
        )
        reviews = {r["symbol"]: r for r in rows if r["kind"] == "pick"}
        comparison = next((r for r in reversed(rows) if r["kind"] == "compare"), None)
        return reviews, comparison

    def news_flags(self) -> set[str]:
        """The tickers with a news flag set, which pauses new trades (BR-021)."""
        rows = self._request(
            "GET", "symbol_flags", params={"select": "symbol", "news_flag": "eq.true"}
        )
        return {r["symbol"] for r in rows}

    def regime_weights(self) -> dict | None:
        """The Settings weights of the one user; the defaults when that is not certain."""
        rows = self._request(
            "GET", "user_settings", params={"select": "regime_weights", "limit": 2}
        )
        return rows[0]["regime_weights"] if len(rows) == 1 else None

    def add(self, row: dict) -> None:
        if self.daily:
            row = {("pick_date" if k == "week_of" else k): v for k, v in row.items()}
        self._request("POST", self.table, json=row)


def _slack_text(value: str) -> str:
    """Text from the model, which has read text from the web, must not mention or link."""
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def brief(day: str, reviews: list[dict], comparison: dict | None, earlier: dict) -> str:
    """The day's AI view in a few lines. ``reviews`` are successful ones, in list order."""
    timing: dict[str, list[str]] = {"enter_today": [], "wait": []}
    changed = []
    for row in reviews:
        symbol, opinion = row["symbol"], row["output"]
        if opinion.get("entry"):
            timing[opinion["entry"]["timing"]].append(symbol)
        last = earlier.get(symbol)
        if last and last["output"].get("verdict") != opinion["verdict"]:
            was = str(last["output"].get("verdict")).title()
            changed.append(f"{symbol} {was} → {opinion['verdict'].title()}")
    lines = [
        f"*AI view of the daily picks, {day}*",
        f"Enter Today: {', '.join(timing['enter_today']) or 'none'}",
        f"Wait: {', '.join(timing['wait']) or 'none'}",
    ]
    if changed:
        lines.append(f"Changed: {'; '.join(changed)}")
    if comparison and comparison["output"]:
        output = comparison["output"]
        for label in ("strongest", "weakest"):
            if output.get(label):
                lines.append(f"{label.title()}: {', '.join(output[label][:3])}")
        lines.append(_slack_text(output["summary"]))
    lines.append("Advisory only: it changes no pick or rule.")
    return "\n".join(lines)


def run(
    store,
    llm,
    data,
    research,
    pause: float = PAUSE_SECONDS,
    send: Callable[[str], None] | None = None,
) -> int:
    """Review what is not yet reviewed; returns the number of failures.

    For the daily list, unchanged reviews are copied from an earlier day, and ``send`` is given
    the day's brief when the model was asked something new.
    """
    picks, week = store.top_picks()
    if not picks:
        print("[INFO] no pick with a contract to review")
        return 0
    saved = store.reviews(week)
    by_symbol = {p["symbol"]: p for p in picks}
    done = {
        r["symbol"]: r
        for r in saved
        if r["kind"] == "pick"
        and r["symbol"] in by_symbol
        and trade.is_current(r["input"], by_symbol[r["symbol"]])
    }
    todo = [p for p in picks if p["symbol"] not in done]
    this_run = {"run_id": str(uuid.uuid4()), "source": "auto", "week_of": week}
    rows = []
    weights = store.regime_weights()
    flagged = store.news_flags()
    earlier, last_comparison = store.earlier(week) if store.daily else ({}, None)
    for row in ai_review.review_each(
        todo, this_run, llm, data, research, pause, weights, flagged, earlier
    ):
        store.add(row)
        rows.append(row)
        reused = " (reused)" if (row["output"] or {}).get("carried_from") else ""
        print(f"[INFO] {row['symbol']}: {row['verdict'] or row['error']}{reused}")
    # Compared again when a review is new, or when the week has no comparison yet.
    stale = any(r["output"] for r in rows) or not any(r["kind"] == "compare" for r in saved)
    order = [p["symbol"] for p in picks]
    everything = [*done.values(), *rows]
    everything.sort(key=lambda r: order.index(r["symbol"]))
    comparison = None
    if stale and not ai_review.out_of_quota(rows):
        comparison = ai_review.carried_comparison(
            last_comparison, everything, this_run, llm
        ) or ai_review.compare(everything, this_run, llm)
        if comparison:
            store.add(comparison)
    asked = any(r["output"] and not r["output"].get("carried_from") for r in rows)
    if send and asked:
        reviewed = [r for r in everything if r["output"]]
        send(brief(week, reviewed, comparison, earlier))
    return sum(1 for r in rows if r["error"])


def main() -> None:
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        print("[INFO] GEMINI_API_KEY is not set; the AI review is off")
        return
    if not SUPABASE_URL or not SUPABASE_KEY:
        sys.exit("SUPABASE_URL and SUPABASE_KEY are required")
    llm = GeminiLLM(key, os.getenv("AI_MODEL") or DEFAULT_MODEL)
    daily = "--daily" in sys.argv[1:]
    with httpx.Client(timeout=30) as client:
        send = (lambda text: daily_job.notify(client, text)) if daily else None
        failed = run(Store(client, daily), llm, *ai_data.providers(), send=send)
    if failed:
        sys.exit(f"{failed} AI review(s) failed; the picks are unaffected")


if __name__ == "__main__":
    main()
