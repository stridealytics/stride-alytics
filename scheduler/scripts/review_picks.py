"""
AI opinion on the top 10 weekly picks. Runs after generate_picks in .github/workflows/weekly.yml.

Advisory only: it reads ``weekly_picks`` and writes ``ai_reviews``. Without GEMINI_API_KEY it does
nothing. A pick already reviewed by this job for the week is skipped, so the Saturday rerun only
retries what failed.
"""

import os
import sys
import uuid

import httpx
from dotenv import load_dotenv

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "backend"))
from app.ai import data as ai_data  # noqa: E402
from app.ai import rules as ai  # noqa: E402
from app.ai import service as ai_review  # noqa: E402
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
)


class Store:
    """The two Supabase tables this job uses (service-role key)."""

    def __init__(self, client: httpx.Client):
        self.client = client

    def _request(self, method: str, table: str, **kwargs):
        headers = {"apikey": SUPABASE_KEY or "", "Authorization": f"Bearer {SUPABASE_KEY}"}
        resp = self.client.request(
            method, f"{SUPABASE_URL}/rest/v1/{table}", headers=headers, **kwargs
        )
        resp.raise_for_status()
        return resp.json() if method == "GET" else None

    def top_picks(self) -> tuple[list[dict], str | None]:
        """The latest week's first ten, in the order the Weekly Picks page shows them."""
        newest = self._request(
            "GET",
            "weekly_picks",
            params={"select": "week_of", "order": "week_of.desc", "limit": 1},
        )
        if not newest:
            return [], None
        week = newest[0]["week_of"]
        rows = self._request(
            "GET",
            "weekly_picks",
            params={
                "select": "*",
                "week_of": f"eq.{week}",
                "order": "confidence.desc,symbol.asc",
                "limit": 50,
            },
        )
        for row in rows:
            for name in NUMERIC:
                if row.get(name) is not None:
                    row[name] = float(row[name])
        return rank_picks(rows)[: ai.TOP_N], week

    def reviewed(self, week: str) -> set[str]:
        rows = self._request(
            "GET",
            "ai_reviews",
            params={
                "select": "symbol",
                "week_of": f"eq.{week}",
                "source": "eq.auto",
                "kind": "eq.pick",
                "output": "not.is.null",
            },
        )
        return {r["symbol"] for r in rows}

    def regime_weights(self) -> dict | None:
        """The Settings weights of the one user; the defaults when that is not certain."""
        rows = self._request(
            "GET", "user_settings", params={"select": "regime_weights", "limit": 2}
        )
        return rows[0]["regime_weights"] if len(rows) == 1 else None

    def add(self, row: dict) -> None:
        self._request("POST", "ai_reviews", json=row)


def run(store, llm, data, research, pause: float = PAUSE_SECONDS) -> int:
    """Review what is not yet reviewed; returns the number of failures."""
    picks, week = store.top_picks()
    if not picks:
        print("[INFO] no weekly picks to review")
        return 0
    done = store.reviewed(week)
    todo = [p for p in picks if p["symbol"] not in done]
    this_run = {"run_id": str(uuid.uuid4()), "source": "auto", "week_of": week}
    rows = []
    weights = store.regime_weights()
    for row in ai_review.review_each(todo, this_run, llm, data, research, pause, weights):
        store.add(row)
        rows.append(row)
        print(f"[INFO] {row['symbol']}: {row['verdict'] or row['error']}")
    # Retried picks arrive last; the comparison reads them in rank order.
    order = [p["symbol"] for p in picks]
    rows.sort(key=lambda r: order.index(r["symbol"]))
    # Compared only when the whole top ten was reviewed together.
    comparison = None if done else ai_review.compare(rows, this_run, llm)
    if comparison:
        store.add(comparison)
    return sum(1 for r in rows if r["error"])


def main() -> None:
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        print("[INFO] GEMINI_API_KEY is not set; the AI review is off")
        return
    if not SUPABASE_URL or not SUPABASE_KEY:
        sys.exit("SUPABASE_URL and SUPABASE_KEY are required")
    llm = GeminiLLM(key, os.getenv("AI_MODEL") or DEFAULT_MODEL)
    with httpx.Client(timeout=30) as client:
        failed = run(Store(client), llm, *ai_data.providers())
    if failed:
        sys.exit(f"{failed} AI review(s) failed; the picks are unaffected")


if __name__ == "__main__":
    main()
