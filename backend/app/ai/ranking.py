"""What the app's own formulas say about a ticker, for the AI review to read.

Read-only: it calls the Analyze page's calculations without changing them, so the two agree. No
account size or holdings go in, so account and correlation rules are not evaluated here.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from app.domain import downtrend as dt
from app.domain import gate as g
from app.services import analysis, regime_service
from app.services.analysis_data import AnalysisData


def your_rules(
    symbol: str, data: AnalysisData, weights: dict[str, float] | None = None
) -> dict[str, Any] | None:
    """The formula ranking and whether new trades are paused; None without price history."""
    bars = data.history(symbol)
    if bars is None:
        return None
    profile = data.profile(symbol)
    dates = data.dates(symbol)
    regime = regime_service.current_regime(weights)
    downtrend = regime.mode == dt.DOWNTREND
    cap = profile.market_cap if profile else None
    is_equity = profile is not None and profile.quote_type == "EQUITY"
    small = is_equity and cap is not None and cap <= g.BASE_MARKET_CAP_MIN
    layer = "base" if not small or (downtrend and symbol in dt.ALLOWED_UNDERLYINGS) else "growth"

    entry = g.evaluate_entry(
        regime=regime,
        equity=0,
        min_equity=0,
        symbol_data=g.SymbolData(
            symbol=symbol,
            fetched=profile is not None,
            quote_type=profile.quote_type if profile else None,
            market_cap=cap,
            next_earnings=dates.next_earnings if dates else None,
        ),
        trade_type="stock",
        layer=layer,
        news_flag=False,
        today=date.today(),
    )
    blocks = [r.message for r in entry.reasons if r.kind == "block"]

    ideas, _, _, _ = analysis._recommendations(
        layer,  # type: ignore[arg-type]
        analysis._technicals(bars),
        analysis._volatility(data.atm_iv(symbol, bars.closes[-1]), []),
        analysis._relative_strength(bars, data.history("SPY"), None, None, None),
        regime.state,
        regime.mode,
        symbol,
        profile,
    )
    ranked = [{"strategy": i.strategy, "score": round(i.match_score)} for i in ideas]
    return {
        "paused": bool(blocks),
        "paused_reasons": blocks,
        "downtrend": downtrend,
        "strategy": ranked[0]["strategy"] if ranked else None,
        "score": ranked[0]["score"] if ranked else None,
        "ranked": ranked,
        "as_of": date.today().isoformat(),
    }
