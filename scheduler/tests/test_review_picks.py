"""The weekly AI review step: what it reviews and skips. No network."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import review_picks  # noqa: E402


class Store:
    def __init__(self, done: set[str]) -> None:
        self.done = done
        self.rows: list[dict] = []

    def top_picks(self):
        return [{"id": None, "symbol": "AAPL"}, {"id": None, "symbol": "MSFT"}], "2026-12-28"

    def reviewed(self, week):
        return self.done

    def regime_weights(self):
        return None

    def add(self, row):
        self.rows.append(row)


class LLM:
    model = "fake"

    def complete_json(self, system, prompt):
        return {"verdict": "support", "summary": "Fine.", "strongest": [], "weakest": []}


class Nothing:
    def __getattr__(self, name):
        return lambda *args: None


def test_reviews_then_compares_as_the_weekly_run():
    store = Store(set())
    assert review_picks.run(store, LLM(), Nothing(), Nothing(), pause=0) == 0
    assert [r["kind"] for r in store.rows] == ["pick", "pick", "compare"]
    assert {r["source"] for r in store.rows} == {"auto"}


def test_a_rerun_skips_what_is_already_reviewed():
    store = Store({"AAPL"})
    review_picks.run(store, LLM(), Nothing(), Nothing(), pause=0)
    assert [r["symbol"] for r in store.rows] == ["MSFT"]


def test_does_nothing_without_a_key(monkeypatch, capsys):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    review_picks.main()
    assert "off" in capsys.readouterr().out
