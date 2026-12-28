"""Downtrend mode (BR-110–117)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.api.v1.endpoints.picks import block_reason, block_tags
from app.domain import downtrend as dt
from app.domain.alerts import MarketInput, PositionInput, evaluate_position

ALICE = {"Authorization": "Bearer dev:alice"}
TODAY = date.today()
EXPIRY = TODAY + timedelta(days=38)

FLAT = [100.0] * 250


def _spread(**over) -> dt.Candidate:
    base = dict(
        symbol="SPY",
        trade_type="call",
        direction="short",
        strike=105.0,
        long_strike=110.0,
        expiry=EXPIRY,
        credit=1.0,
        delta=0.17,
    )
    return dt.Candidate(**{**base, **over})


def _rules(mode: str | None, c: dt.Candidate) -> set[str]:
    return {rule for rule, _ in dt.entry_reasons(mode, c, TODAY)}


# ---------------------------------------------------------------------- market mode


@pytest.mark.parametrize(
    "tail, mode",
    [
        ([], "normal"),
        ([99.5], "caution"),
        ([98.0, 98.0], "caution"),
        ([98.0, 98.0, 98.0], "downtrend"),
        ([98.0, 98.0, 98.0, 101.0], "caution"),  # recovering: nothing new yet
        ([98.0, 98.0, 98.0, 101.0, 101.0, 101.0], "normal"),
        ([98.0, 98.0, 98.0, 101.0, 99.8], "downtrend"),  # the recovery failed
        ([99.5, 101.0, 101.0], "caution"),
    ],
)
def test_market_mode(tail: list[float], mode: str) -> None:
    assert dt.market_mode(FLAT + tail) == mode


def test_market_mode_needs_200_closes() -> None:
    assert dt.market_mode([100.0] * 199) is None


# ---------------------------------------------------------------------- entry rules


def test_a_conforming_spread_passes_only_a_confirmed_downtrend() -> None:
    assert _rules("downtrend", _spread()) == set()
    assert _rules("normal", _spread()) == set()


@pytest.mark.parametrize(
    "over",
    [
        {"symbol": "AAPL"},
        {"expiry": TODAY + timedelta(days=29)},
        {"expiry": TODAY + timedelta(days=46)},
        {"delta": 0.30},
        {"delta": None},
        {"credit": 5.0},
    ],
)
def test_downtrend_entry_limits(over: dict) -> None:
    assert _rules("downtrend", _spread(**over)) == {"BR-114"}


@pytest.mark.parametrize("mode", ["caution", "downtrend", None])
@pytest.mark.parametrize(
    "over, rule",
    [
        ({"long_strike": None}, "BR-111"),
        ({"symbol": "SQQQ", "trade_type": "stock", "direction": "long"}, "BR-112"),
        ({"trade_type": "put", "long_strike": None}, "BR-113"),
        ({"trade_type": "put", "long_strike": 100.0}, "BR-113"),  # put credit spread
        ({"trade_type": "call", "direction": "long"}, "BR-113"),
        ({"strategy": "Poor Man's Covered Call (PMCC)"}, "BR-113"),
    ],
)
def test_banned_while_the_block_is_on(mode: str | None, over: dict, rule: str) -> None:
    assert rule in _rules(mode, _spread(**over))


def test_bans_do_not_apply_in_a_normal_market() -> None:
    assert _rules("normal", _spread(long_strike=None)) == set()


def test_size_limits() -> None:
    def rules(risk: float, held: float) -> int:
        return len(
            dt.size_reasons(risk, equity=100_000, base_risk_pct=1.25, open_bearish_risk=held)
        )

    assert rules(625, 0) == 0
    assert rules(626, 0) == 1
    assert rules(600, 4_500) == 1


# ---------------------------------------------------------------------- API


def _portfolio(client: TestClient) -> str:
    return client.post("/api/v1/portfolio", headers=ALICE, json={"name": "P"}).json()[
        "portfolio_id"
    ]


def _body(pid: str, **over) -> dict:
    body = {
        "portfolio_id": pid,
        "symbol": "SPY",
        "trade_type": "call",
        "direction": "short",
        "entry_price": 1.0,
        "quantity": 1,
        "entry_date": TODAY.isoformat(),
        "strike": 105,
        "long_strike": 110,
        "expiry": EXPIRY.isoformat(),
    }
    return {**body, **over}


def _post(client: TestClient, pid: str, **over):
    return client.post("/api/v1/trades", headers=ALICE, json=_body(pid, **over))


def _blocked_by(response) -> set[str]:
    assert response.status_code == 409, response.text
    return {r["rule_id"] for r in response.json()["error"]["details"]["reasons"]}


@pytest.fixture
def downtrend(regime_inputs, position_data):
    regime_inputs.falling_market()
    # Calm VIX, so BR-015 (score below 25) does not block too.
    regime_inputs.vix = [15.0] * 250
    position_data.by_symbol["SPY"] = MarketInput(
        available=True, spot=100.0, mark=1.0, delta=0.17, theta=-1.0, iv=0.2
    )
    client_settings = {"account_size": 100_000}
    return client_settings


def test_downtrend_accepts_a_call_credit_spread(client: TestClient, downtrend) -> None:
    client.put("/api/v1/settings", headers=ALICE, json=downtrend)
    r = _post(client, _portfolio(client), risk_amount=1)
    assert r.status_code == 201, r.text
    body = r.json()
    # Risk and credit come from the legs, not from the client.
    assert (body["long_strike"], body["credit"], body["risk_amount"]) == (110, 1.0, 400.0)


@pytest.mark.parametrize(
    "over, rule",
    [
        ({"long_strike": None}, "BR-111"),
        ({"trade_type": "put", "long_strike": None, "strike": 95}, "BR-113"),
        ({"symbol": "AAPL"}, "BR-114"),
        ({"quantity": 2}, "BR-115"),
    ],
)
def test_downtrend_refusals(client: TestClient, downtrend, over: dict, rule: str) -> None:
    client.put("/api/v1/settings", headers=ALICE, json=downtrend)
    assert rule in _blocked_by(_post(client, _portfolio(client), **over))


def test_caution_refuses_even_the_spread(client: TestClient, regime_inputs) -> None:
    regime_inputs.just_below()
    assert "BR-010" in _blocked_by(_post(client, _portfolio(client)))


@pytest.mark.parametrize(
    "over, rule",
    [
        ({"long_strike": None}, "BR-111"),
        ({"symbol": "SQQQ", "trade_type": "stock", "direction": "long"}, "BR-112"),
        ({"trade_type": "put", "long_strike": None, "strike": 95}, "BR-113"),
    ],
)
def test_bans_survive_switching_the_gate_off(
    client: TestClient, regime_inputs, over: dict, rule: str
) -> None:
    regime_inputs.falling_market()
    client.put("/api/v1/settings", headers=ALICE, json={"enforce_gate": False})
    if over.get("trade_type") == "stock":
        over = {**over, "strike": None, "expiry": None, "long_strike": None}
    assert rule in _blocked_by(_post(client, _portfolio(client), **over))


@pytest.mark.parametrize(
    "over",
    [
        {"long_strike": 100},  # bought call below the sold one
        {"entry_price": 5.0},  # credit not below the width
        {"direction": "long"},
        {"expiry": None},
    ],
)
def test_bad_spreads_are_rejected(client: TestClient, over: dict) -> None:
    assert _post(client, _portfolio(client), **over).status_code == 422


def test_sizing_in_a_downtrend(client: TestClient, downtrend) -> None:
    client.put("/api/v1/settings", headers=ALICE, json=downtrend)

    def size(**over) -> dict:
        body = {"layer": "base", "max_loss_per_contract": 200, **over}
        return client.post("/api/v1/sizing/calculate", headers=ALICE, json=body).json()["data"]

    ok = size()
    assert (ok["blocked"], ok["quantity"], ok["risk_amount"]) == (False, 3, 600)
    assert size(layer="growth")["blocked"] is True
    assert size(max_loss_per_contract=700)["blocked"] is True


def test_analysis_offers_only_the_spread_on_spy(
    client: TestClient, downtrend, analysis_data
) -> None:
    analysis_data.profiles["SPY"] = analysis_data.profiles["AAPL"]
    analysis_data.bars["SPY"] = analysis_data.bars["SPY"]
    d = client.get("/api/v1/analysis/SPY", headers=ALICE).json()
    d = d.get("data", d)
    assert {r["strategy"] for r in d["recommendations"]} <= {"Call Credit Spread"}
    assert d["gate"]["market_status"] != "blocked"


# ---------------------------------------------------------------------- picks, alerts


def _pick(**over) -> dict:
    base = {
        "symbol": "SPY",
        "side": "call",
        "strike": 105.0,
        "long_strike": 110.0,
        "expiry": EXPIRY.isoformat(),
        "entry_price": 1.0,
        "delta": 0.17,
        "rationale": "Bear Call Spread; option score 7/9",
    }
    return {**base, **over}


def test_pick_blocking() -> None:
    assert block_reason("downtrend", _pick(), TODAY) is None
    assert block_reason("caution", _pick(), TODAY)
    assert block_reason("downtrend", _pick(side="put", long_strike=None), TODAY)
    assert block_reason("downtrend", _pick(long_strike=None), TODAY)
    assert block_reason("downtrend", _pick(side="stock"), TODAY)
    assert block_reason("normal", _pick(side="put"), TODAY) is None


def test_pick_tags_tell_the_cards_apart() -> None:
    def labels(**over) -> list[str]:
        return [t["label"] for t in block_tags("downtrend", _pick(**over), TODAY)]

    assert labels() == []
    assert labels(symbol="NVDA", side="put", long_strike=None) == [
        "Needs Stock to Hold Up",
        "Single Stock Not Allowed",
    ]
    assert labels(long_strike=None) == ["Unlimited Loss Risk"]
    assert labels(symbol="NVDA", side="stock") == ["Single Stock Not Allowed", "No Trade Details"]
    assert labels(delta=0.12) == labels(delta=0.25) == ["Strike Too Close / Far"]
    assert labels(expiry=(TODAY + timedelta(days=20)).isoformat()) == ["Expires Too Soon / Late"]
    assert labels(expiry=(TODAY + timedelta(days=60)).isoformat()) == ["Expires Too Soon / Late"]
    strangle = {"side": "stock", "symbol": "GOOGL", "rationale": "Iron Condor / Short Strangle; x"}
    assert labels(**strangle)[0] == "Unlimited Loss Risk"
    assert block_tags("caution", _pick(**strangle), TODAY)[0]["banned"] is True
    bought = {**strangle, "rationale": "Straddle / Strangle / Calendar"}
    assert "Unlimited Loss Risk" not in labels(**bought)
    (waiting,) = block_tags("caution", _pick(), TODAY)
    assert waiting["label"] == "Waiting for Recovery" and "BR-110" in waiting["rule"]


def test_stored_picks_no_longer_name_the_short_strangle() -> None:
    old = "This strategy is not a single short put or call."
    rationale, note = dt.pick_text("Iron Condor / Short Strangle; IV rank 65", old)
    assert rationale == "Iron Condor; IV rank 65"
    assert note is not None and note.startswith("Alpha doesn't choose contracts for Iron Condors")
    assert dt.pick_text("Directional Spread", old) == ("Directional Spread", old)
    assert dt.pick_text(None, None) == (None, None)


def _alert_codes(mark: float, days: int = 38) -> dict[str, str]:
    pos = PositionInput(
        trade_id="t",
        symbol="SPY",
        trade_type="call",
        direction="short",
        quantity=1,
        entry_price=1.0,
        strike=105,
        long_strike=110,
        expiry=TODAY + timedelta(days=days),
        risk_amount=400,
    )
    market = MarketInput(available=True, spot=100.0, mark=mark, delta=0.17, long_delta=0.05)
    alert = evaluate_position(pos, market, today=TODAY)
    assert alert.position_delta == -12.0
    return {r.code: r.severity for r in alert.reasons}


def test_spread_exits() -> None:
    assert _alert_codes(0.5)["profit_target"] == "warning"
    assert _alert_codes(2.0)["stop_loss"] == "critical"
    assert "stop_loss" not in _alert_codes(1.9)
    assert _alert_codes(1.0, days=21)["time_exit"] == "warning"
    assert "time_exit" not in _alert_codes(1.0, days=22)


@pytest.mark.parametrize(
    ("kind", "label"),
    [
        ("iron_condor", "Needs Stock to Hold Up"),
        ("bull_call_debit", "Needs Stock to Hold Up"),
        ("bear_put_debit", "Debit Spread Not Allowed"),
    ],
)
def test_stored_spreads_are_blocked_while_the_market_is_down(kind: str, label: str) -> None:
    pick = _pick(side="stock", strike=None, long_strike=None, spread={"kind": kind})
    assert block_reason("normal", pick, TODAY) is None
    assert block_reason("downtrend", pick, TODAY)
    assert label in [tag["label"] for tag in block_tags("downtrend", pick, TODAY)]
