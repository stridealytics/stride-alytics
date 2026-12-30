"""Saved option prices for the picks."""

import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import snapshot_options as job  # noqa: E402

OPEN = datetime(2026, 12, 28, 17, 0, tzinfo=timezone.utc)  # Monday, noon in New York
CLOSED = datetime(2026, 12, 27, 17, 0, tzinfo=timezone.utc)  # Sunday


class Quotes:
    def traded_on(self, day):
        return True


class Store:
    def __init__(self):
        self.saved: list[dict] = []
        self.pruned = False

    def picks(self, since):
        return [
            {"symbol": "OLD", "expiry": None, "week_of": "2026-12-21"},
            {"symbol": "aaa", "expiry": "2027-02-19", "week_of": "2026-12-28"},
            {"symbol": "BBB", "expiry": None, "week_of": "2026-12-28"},
        ]

    def daily_picks(self, since):
        return []

    def save(self, rows):
        self.saved += rows

    def prune(self, today, cutoff):
        self.pruned = True


def load(symbol, expiry):
    if symbol == "BBB":
        return 50.0, [{"expiry": "2027-01-15"}], "synthetic"
    assert (symbol, expiry) == ("AAA", "2027-02-19")
    return 100.0, [{"expiry": "2027-01-15"}, {"expiry": "2027-02-19"}], "live"


def test_only_live_prices_of_the_newest_picks_are_saved():
    store = Store()
    assert job.run(store, Quotes(), OPEN, load) == 0
    assert [(r["symbol"], r["expiry"]) for r in store.saved] == [
        ("AAA", "2027-01-15"),
        ("AAA", "2027-02-19"),
    ]
    assert store.pruned


def test_nothing_is_touched_while_the_market_is_closed():
    store = Store()
    assert job.run(store, Quotes(), CLOSED, load) == 0
    assert not store.saved and not store.pruned


def test_a_run_that_saves_nothing_fails():
    assert job.run(Store(), Quotes(), OPEN, lambda s, e: (1.0, [], "synthetic")) == 1
