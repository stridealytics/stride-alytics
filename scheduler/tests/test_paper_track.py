import importlib
import os
import sys
from datetime import date, datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
job = importlib.import_module("paper_track")
paper = job.paper
Quote = paper.Quote

CALL_SPREAD = [
    {"action": "Sell", "type": "call", "strike": 110.0},
    {"action": "Buy", "type": "call", "strike": 115.0},
]
DEBIT = [
    {"action": "Buy", "type": "call", "strike": 100.0},
    {"action": "Sell", "type": "call", "strike": 110.0},
]
FAR = date(2026, 3, 20)
TODAY = date(2026, 1, 6)


def test_fills_take_the_unfavourable_side():
    quotes = [Quote(1.50, 1.60), Quote(0.40, 0.50)]
    assert paper.fill(CALL_SPREAD, quotes, opening=True) == 1.00
    assert paper.fill(CALL_SPREAD, quotes, opening=False) == -1.20


def test_a_zero_bid_closes_a_bought_leg_but_opens_nothing():
    quotes = [Quote(0.05, 0.10), Quote(0.0, 0.05)]
    assert paper.fill(CALL_SPREAD, quotes, opening=False) == -0.10
    assert paper.fill(CALL_SPREAD, [Quote(0.0, 0.05), Quote(0.0, 0.05)], opening=True) is None
    assert paper.fill(CALL_SPREAD, [Quote(1.0, 1.1), None], opening=False) is None
    assert paper.fill(CALL_SPREAD, [Quote(1.0, 1.1), Quote(0.0, 0.0)], opening=False) is None


def test_credit_exits():
    def reason(cost, expiry=FAR):
        return paper.exit_reason("call_spread", "", CALL_SPREAD, 1.0, -cost, expiry, TODAY)

    assert reason(0.50) == "target"
    assert reason(2.00) == "stop"
    assert reason(1.20) is None
    assert reason(1.20, date(2026, 1, 27)) == "time"
    assert reason(1.20, date(2026, 1, 28)) is None


def test_debit_versions_take_profit_at_different_prices():
    # Paid 4 on a 10 wide spread: maximum profit 6.
    def reason(variant, value):
        return paper.exit_reason("bull_call_debit", variant, DEBIT, -4.0, value, FAR, TODAY)

    assert reason("A", 7.0) == "target"
    assert reason("B", 7.0) is None
    assert reason("B", 8.5) == "target"
    assert reason("A", 2.0) == "stop"


def test_profit_is_after_fees_and_risk_needs_a_sensible_fill():
    assert paper.net_pnl(1.0, -0.5, 2, 0.65) == 47.40
    assert paper.max_loss("call_spread", CALL_SPREAD, 1.0) == 400.0
    assert (
        paper.max_loss("short_put", [{"action": "Sell", "type": "put", "strike": 90.0}], 1.5)
        == 8850
    )
    assert paper.max_loss("bull_call_debit", DEBIT, -4.0) == 400.0
    assert paper.max_loss("call_spread", CALL_SPREAD, -0.1) is None
    assert paper.max_loss("bull_call_debit", DEBIT, -10.0) is None


def test_a_call_without_a_bought_leg_is_not_tracked():
    row = {
        "strategy": "Bear Call Spread",
        "contract_strike": 110,
        "contract_expiry": "2026-03-20",
    }
    assert paper.contract_from_watchlist(row) is None
    assert (
        paper.contract_from_watchlist({**row, "contract_long_strike": 115})["legs"] == CALL_SPREAD
    )


def test_summary_counts_the_losing_run_and_flags_small_samples():
    def trade(day, pnl):
        return {
            "strategy": "short_put",
            "variant": "",
            "published": True,
            "status": "closed",
            "closed_on": f"2026-01-{day:02d}",
            "realized_pnl": pnl,
            "max_loss": 1000,
        }

    [row] = paper.summarize([trade(1, 50), trade(2, -100), trade(3, -20), trade(4, 30)])
    assert (row["closed"], row["win_rate"], row["total_profit"]) == (4, 50.0, -40)
    assert (row["worst_losing_run"], row["worst_losing_run_amount"]) == (2, -120)
    assert row["return_on_risk"] == -1.0 and row["too_early"]


class FakeStore:
    def __init__(self, watchlist, picks=(), trades=()):
        self.tables = {
            "weekly_watchlist": watchlist,
            "weekly_picks": [{"symbol": s} for s in picks],
            "paper_trades": list(trades),
        }
        self.marks, self.closed, self.closes = [], {}, []

    def get(self, table, **params):
        rows = self.tables[table]
        if params.get("status") == "eq.open":
            return [r for r in rows if r["status"] == "open"]
        return rows

    def newest_day(self, before):
        return "2026-01-02"

    def add_trade(self, trade):
        rows = self.tables["paper_trades"]
        rows.append({**trade, "id": str(len(rows)), "status": "open"})

    def add_mark(self, mark):
        self.marks.append(mark)

    def add_closes(self, rows):
        self.closes += rows

    def close_trade(self, trade_id, fields):
        self.closed[trade_id] = fields


class FakeQuotes:
    def __init__(self, by_strike, open_today=True):
        self.by_strike, self.open_today = by_strike, open_today

    def traded_on(self, day):
        return self.open_today

    def closes(self, symbol, start=None):
        return [(start or date(2026, 1, 5), 100.0, 0.0)]

    def quotes(self, symbol, expiry, legs):
        return [self.by_strike.get(leg["strike"]) for leg in legs]


def _watch(ticker, **contract):
    return {"ticker": ticker, "date": "2026-01-02", **contract}


WATCHLIST = [
    _watch(
        "AAA",
        strategy="Bull Call Debit Spread",
        contract_spread={
            "kind": "bull_call_debit",
            "expiry": "2026-03-20",
            "legs": DEBIT,
        },
    ),
    _watch("BBB", strategy="Short Put", contract_strike=90, contract_expiry="2026-03-20"),
    _watch("CCC", strategy="Short Put"),
]
QUOTES = {100.0: Quote(5.8, 6.0), 110.0: Quote(2.0, 2.1), 90.0: Quote(1.5, 1.6)}
NOON = datetime(2026, 1, 5, 17, 30, tzinfo=timezone.utc)  # Monday 12:30 in New York


def test_entry_opens_each_contract_once_and_marks_the_published_ones():
    store = FakeStore(WATCHLIST, picks=["AAA"])
    job.run(store, FakeQuotes(QUOTES), NOON)
    trades = store.tables["paper_trades"]
    assert [(t["symbol"], t["variant"], t["published"]) for t in trades] == [
        ("AAA", "A", True),
        ("AAA", "B", True),
        ("BBB", "", False),
    ]
    assert trades[0]["open_cash"] == -4.0 and trades[2]["open_cash"] == 1.5
    job.run(store, FakeQuotes(QUOTES), NOON)
    assert len(store.tables["paper_trades"]) == 3


def test_the_next_day_closes_at_the_target_and_flags_missing_quotes():
    store = FakeStore(WATCHLIST)
    job.run(store, FakeQuotes(QUOTES), NOON)
    tuesday = datetime(2026, 1, 6, 17, 30, tzinfo=timezone.utc)
    job.run(store, FakeQuotes({90.0: Quote(0.6, 0.7)}), tuesday)
    assert store.closed["2"]["exit_reason"] == "target"
    assert store.closed["2"]["realized_pnl"] == 78.70  # (1.50 - 0.70) * 100 - 2 * 0.65
    assert "0" not in store.closed
    assert [m["note"] for m in store.marks] == ["quote missing", "quote missing", None]


def test_nothing_happens_outside_market_hours_or_on_a_holiday():
    for quotes, now in (
        (FakeQuotes(QUOTES), datetime(2026, 1, 5, 23, 0, tzinfo=timezone.utc)),
        (FakeQuotes(QUOTES, open_today=False), NOON),
    ):
        store = FakeStore(WATCHLIST)
        assert job.run(store, quotes, now) == 0
        assert store.tables["paper_trades"] == []


def test_share_closes_include_each_passed_expiry():
    trades = [{"symbol": "AAA", "expiry": "2025-12-19"}]
    store = FakeStore([], picks=["BBB"], trades=trades)
    job.record_closes(store, FakeQuotes({}), TODAY)
    assert {(r["symbol"], r["as_of"]) for r in store.closes} == {
        ("AAA", "2026-01-05"),
        ("AAA", "2025-12-19"),
        ("BBB", "2026-01-05"),
    }
    assert store.closes[0]["split_ratio"] is None
