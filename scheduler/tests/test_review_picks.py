"""The weekly AI review step: what it reviews and skips. No network."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import review_picks  # noqa: E402


def _pick(symbol: str, strike: float | None = 100) -> dict:
    return {"id": None, "symbol": symbol, "side": "put", "strike": strike}


def _saved(symbol: str, strike: float = 100) -> dict:
    facts = {"pick": _pick(symbol, strike)}
    opinion = {"verdict": "support", "summary": "Fine."}
    return {"kind": "pick", "symbol": symbol, "input": facts, "output": opinion}


class Store:
    def __init__(self, saved: list[dict] | None = None, picks: list[dict] | None = None) -> None:
        self.saved = saved or []
        self.picks = picks or [_pick("AAPL"), _pick("MSFT")]
        self.rows: list[dict] = []

    def top_picks(self):
        return self.picks, "2026-12-28"

    def reviews(self, week):
        return self.saved

    def news_flags(self):
        return set()

    def regime_weights(self):
        return None

    def add(self, row):
        self.rows.append(row)


class LLM:
    model = "fake"

    def complete_json(self, system, prompt, schema=None):
        return {"verdict": "support", "summary": "Fine.", "strongest": [], "weakest": []}


class Nothing:
    def __getattr__(self, name):
        return lambda *args: None


def _run(store) -> int:
    return review_picks.run(store, LLM(), Nothing(), Nothing(), pause=0)


def test_reviews_then_compares_as_the_weekly_run():
    store = Store()
    assert _run(store) == 0
    assert [r["kind"] for r in store.rows] == ["pick", "pick", "compare"]
    assert {r["source"] for r in store.rows} == {"auto"}


def test_a_rerun_reviews_what_is_missing_and_compares_all_again():
    store = Store([_saved("AAPL")])
    _run(store)
    assert [(r["kind"], r["symbol"]) for r in store.rows] == [("pick", "MSFT"), ("compare", "")]
    assert [r["symbol"] for r in store.rows[-1]["input"]["reviews"]] == ["AAPL", "MSFT"]


def test_a_rerun_with_nothing_new_asks_nothing():
    comparison = {"kind": "compare", "symbol": "", "input": {}, "output": {"summary": "Both."}}
    store = Store([_saved("AAPL"), _saved("MSFT"), comparison])
    assert _run(store) == 0 and store.rows == []


def test_a_changed_contract_is_reviewed_again():
    store = Store([_saved("AAPL", strike=90), _saved("MSFT")])
    _run(store)
    assert [r["symbol"] for r in store.rows] == ["AAPL", ""]


def test_the_ten_are_the_first_picks_with_a_contract(monkeypatch):
    rows = [{**_pick("AAA", None), "week_of": "2026-12-28", "confidence": 0.9}]
    rows += [{**_pick(f"T{i:02d}"), "week_of": "2026-12-28", "confidence": 0.8} for i in range(12)]
    store = review_picks.Store(client=None)
    monkeypatch.setattr(store, "_request", lambda *args, **kwargs: rows)

    picks, _ = store.top_picks()
    assert [p["symbol"] for p in picks] == [f"T{i:02d}" for i in range(10)]


def test_does_nothing_without_a_key(monkeypatch, capsys):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    review_picks.main()
    assert "off" in capsys.readouterr().out
