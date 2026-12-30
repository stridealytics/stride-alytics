"""The weekly AI review step: what it reviews and skips. No network."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import review_picks  # noqa: E402


def _pick(symbol: str, strike: float | None = 100) -> dict:
    return {"id": None, "symbol": symbol, "side": "put", "strike": strike}


def _saved(symbol: str, strike: float = 100) -> dict:
    facts = {"pick": _pick(symbol, strike)}
    opinion = {"verdict": "support", "summary": "Fine."}
    return {"kind": "pick", "symbol": symbol, "input": facts, "output": opinion}


class Store:
    daily = False

    def __init__(self, saved: list[dict] | None = None, picks: list[dict] | None = None) -> None:
        self.saved = saved or []
        self.picks = picks or [_pick("AAPL"), _pick("MSFT")]
        self.rows: list[dict] = []
        self.last: dict = {}
        self.comparison: dict | None = None

    def top_picks(self):
        return self.picks, "2026-12-28"

    def reviews(self, week):
        return self.saved

    def earlier(self, day):
        return self.last, self.comparison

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


def _facts(pick, *args) -> dict:
    return {
        "pick": pick,
        "technicals": {"price": 100.0},
        "today_signals": {"wait_reason": None},
        "allowed_strategies": [],
        "your_rules": None,
    }


def _earlier(symbol: str, verdict: str = "support") -> dict:
    return {
        "symbol": symbol,
        "pick_date": "2026-12-28",
        "model": "fake",
        "prompt_version": review_picks.ai.PROMPT_VERSION,
        "input": _facts(_pick(symbol)),
        "output": {"verdict": verdict, "summary": "Fine.", "score": 7},
    }


def _daily_store(monkeypatch, *earlier: dict) -> Store:
    monkeypatch.setattr(review_picks.ai_data, "facts", _facts)
    store = Store()
    store.daily = True
    store.top_picks = lambda: (store.picks, "2026-12-29")
    store.last = {r["symbol"]: r for r in earlier}
    return store


def _send(store) -> list[str]:
    sent: list[str] = []
    review_picks.run(store, LLM(), Nothing(), Nothing(), pause=0, send=sent.append)
    return sent


def test_unchanged_daily_reviews_and_their_comparison_are_copied(monkeypatch):
    store = _daily_store(monkeypatch, _earlier("AAPL"), _earlier("MSFT"))
    opinion = _earlier("AAPL")["output"]
    compared = [{"symbol": symbol, **opinion} for symbol in ("AAPL", "MSFT")]
    store.comparison = {
        "model": "fake",
        "input": {"reviews": compared},
        "output": {"summary": "Both.", "strongest": [], "weakest": []},
    }
    monkeypatch.setattr(LLM, "complete_json", lambda *args: pytest.fail("the model was asked"))

    assert _send(store) == []  # nothing new, so no brief
    assert [r["output"].get("carried_from") for r in store.rows[:2]] == ["2026-12-28"] * 2
    assert store.rows[-1]["output"]["summary"] == "Both."


def test_the_brief_says_what_to_enter_and_what_changed(monkeypatch):
    store = _daily_store(monkeypatch)
    store.last = {"AAPL": {**_earlier("AAPL", "avoid"), "prompt_version": 0}}
    answer = {
        "verdict": "support",
        "summary": "Fine <!channel>.",
        "entry": {"timing": "enter_today", "reason": "Quiet day."},
        "strongest": ["AAPL"],
        "weakest": ["MSFT"],
    }
    monkeypatch.setattr(LLM, "complete_json", lambda *args: answer)

    [text] = _send(store)
    assert "2026-12-29" in text and "Enter Today: AAPL, MSFT" in text and "Wait: none" in text
    assert "Changed: AAPL Avoid → Support" in text
    assert "Strongest: AAPL" in text and "Weakest: MSFT" in text
    assert "<!channel>" not in text and "&lt;!channel&gt;" in text


def test_the_weekly_run_reads_no_earlier_reviews(monkeypatch):
    store = Store()
    store.earlier = lambda day: pytest.fail("weekly reviews are never reused")
    assert _run(store) == 0
