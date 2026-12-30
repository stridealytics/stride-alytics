"""Publishing and paper tracking the daily list."""

import os
import sys
from datetime import date, datetime, timezone

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import generate_daily_picks as job  # noqa: E402
import paper_track  # noqa: E402

NOON = datetime(2026, 12, 30, 16, 0, tzinfo=timezone.utc)  # Wednesday, 11:00 in New York


def _watch(ticker: str, price: float = 100, **extra) -> dict:
    return {
        "ticker": ticker,
        "price": price,
        "option_score": 7,
        "iv_30d": 0.3,
        "strategy": "Short Put",
        "trend": "Above 20",
        "contract_note": None,
        "contract_strike": 90,
        "contract_credit": 1.2,
        "contract_delta": -0.14,
        "contract_expiry": "2027-02-19",
        **extra,
    }


def test_build_compares_with_the_previous_published_day_and_names_the_dropped():
    previous_picks = [
        {"symbol": "AAA", "days_listed": 1},
        {"symbol": "GONE", "days_listed": 4},
        {"symbol": "LOW", "days_listed": 1},
    ]
    rows = [_watch("AAA", 97), _watch("BBB"), _watch("LOW", option_score=5)]
    picks, dropped = job.build(
        rows,
        "2026-12-30",
        {},
        "2026-12-29",
        {"AAA": {"price": 100, "iv_30d": 0.28, "trend": "Above 20", "strategy": "Short Put"}},
        previous_picks,
        top_n=2,
    )
    assert [(p["symbol"], p["day_status"], p["days_listed"]) for p in picks] == [
        ("AAA", "repeat", 2),
        ("BBB", "new", 1),
    ]
    assert picks[0]["price_change_pct"] == -3.0 and "week_of" not in picks[0]
    assert picks[0]["compared_to"] == "2026-12-29"
    assert [(d["symbol"], d["reason"]) for d in dropped] == [
        ("GONE", "screen"),
        ("LOW", "ranked_out"),
    ]
    assert len({frozenset(p) for p in picks}) == 1  # a bulk insert needs equal keys


class Store:
    def __init__(self, published: list[dict] | None = None):
        self.rows = published or []
        self.added: dict[str, list] = {}
        self.filled: list[str] = []

    def previous_day(self, day):
        return None

    def published(self, day):
        return self.rows

    def add(self, table, rows):
        self.added[table] = rows

    def fill_contract(self, day, symbol, fields):
        self.filled.append(symbol)


class Quotes:
    def __init__(self, open_today: bool = True):
        self.open_today = open_today

    def traded_on(self, day):
        return self.open_today

    def closes_for_trend(self, symbol):
        return []


@pytest.fixture
def watchlist(monkeypatch: pytest.MonkeyPatch):
    listed = {"day": "2026-12-30", "rows": [_watch("AAA"), _watch("BBB")]}
    monkeypatch.setattr(
        job.weekly, "fetch_latest_watchlist", lambda c: (listed["day"], listed["rows"])
    )
    monkeypatch.setattr(job, "SLACK_WEBHOOK", "")  # never post from a test
    monkeypatch.setattr(job.weekly, "fetch_liquidity", lambda c, d: {})
    monkeypatch.setattr(job.weekly, "lookup_company_names", lambda s: {"AAA": "Alpha Co"})
    return listed


def test_a_trading_day_is_published_once(watchlist):
    store = Store()
    assert job.run(store, None, Quotes(), NOON) == 0
    assert [p["company_name"] for p in store.added["daily_picks"]] == ["Alpha Co", None]

    again = Store([{"symbol": "AAA", "strike": None, "spread": None}, {"symbol": "BBB", "strike": 90}])
    assert job.run(again, None, Quotes(), NOON) == 0
    assert again.added == {} and again.filled == ["AAA"]


def test_nothing_is_published_on_a_holiday_from_old_data_or_without_contracts(watchlist):
    store = Store()
    assert job.run(store, None, Quotes(open_today=False), NOON) == 0

    watchlist["day"] = "2026-12-29"
    with pytest.raises(RuntimeError, match="stale"):
        job.run(store, None, Quotes(), NOON)

    watchlist["day"] = "2026-12-30"
    watchlist["rows"] = [_watch("AAA", contract_strike=None)]
    assert job.run(store, None, Quotes(), NOON) == 1
    assert store.added == {}


def test_the_slack_summary_lists_only_new_picks_that_may_be_traded():
    base = {"rationale": "Short Put; x", "side": "put", "strike": 90.0, "entry_price": 1.2}
    picks = [
        {**base, "symbol": "AAA", "day_status": "new", "wait_reason": None, "daily_score": 80,
         "expiry": "2027-02-19"},
        {**base, "symbol": "BBB", "day_status": "new", "wait_reason": "Sharp", "daily_score": 40,
         "expiry": "2027-02-19"},
    ]
    normal = job.summary(picks, "normal", "2026-12-30")
    assert "1. AAA  Short Put  Score 80  Credit 1.20" in normal and "BBB" not in normal
    blocked = job.summary(picks, "caution", "2026-12-30")
    assert "AAA" not in blocked and "No new pick to enter today." in blocked


@pytest.mark.parametrize(
    ("closed_on", "source_date", "blocked"),
    [
        ("2026-12-23", "2026-12-01", True),  # 5 weekdays ago
        ("2026-12-22", "2026-12-01", False),
        (None, "2026-12-30", True),  # already entered today
    ],
)
def test_a_closed_trade_is_not_reentered_for_five_weekdays(closed_on, source_date, blocked):
    trade = {"status": "closed", "closed_on": closed_on, "source_date": source_date}
    assert paper_track.blocked(trade, date(2026, 12, 30)) is blocked
