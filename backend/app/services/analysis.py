"""Ticker analysis: validate the symbol, fetch concurrently with limits, apply the gate.

Only live data is used. A section whose data cannot be fetched says so; it is never estimated.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from functools import partial
from typing import TYPE_CHECKING, Any, Literal, TypeVar

from app.api.v1.schemas import analysis as s
from app.domain import downtrend as dt
from app.domain import gate as g
from app.domain import indicators as ind
from app.domain import iv_rank
from app.domain import recommend
from app.domain import valuation as val
from app.domain.allocation import layer_split
from app.domain.correlation import correlations_with_held
from app.services.analysis_data import AnalysisData, AtmIv, Bars, EventDates, Growth, Profile
from app.services.position_data import PositionDataProvider
from app.services.returns_data import ReturnsProvider
from app.utils.logger import get_logger

# The weekly AI job reuses the ranking here without the web server installed, so anything that
# needs FastAPI or the database is imported where it is used.
if TYPE_CHECKING:
    from app.api.deps import Ctx
    from app.services.trading import Account

log = get_logger(__name__)

SECTION_TIMEOUT_SECONDS = 10.0
SYMBOL_PATTERN = re.compile(r"^[A-Z][A-Z0-9]{0,5}(-[A-Z]{1,2})?$")
SECTOR_ETFS = {
    "Technology": "XLK",
    "Financial Services": "XLF",
    "Healthcare": "XLV",
    "Consumer Cyclical": "XLY",
    "Consumer Defensive": "XLP",
    "Energy": "XLE",
    "Industrials": "XLI",
    "Basic Materials": "XLB",
    "Real Estate": "XLRE",
    "Utilities": "XLU",
    "Communication Services": "XLC",
}
PERIODS: tuple[tuple[Literal["1m", "3m", "6m"], int], ...] = (("1m", 21), ("3m", 63), ("6m", 126))

# A bounded pool: a hung provider call keeps its thread, so it must not be able to take them all.
_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="analysis")

T = TypeVar("T")


class InvalidSymbolError(Exception):
    """The text is not shaped like a ticker."""


class UnknownSymbolError(Exception):
    """No live price history: the symbol is unknown or its data is unavailable."""


def parse_symbol(raw: str) -> str:
    """Upper-case, and use Yahoo's hyphen for share classes (``BRK.B`` -> ``BRK-B``)."""
    symbol = raw.strip().upper().replace(".", "-")
    if not SYMBOL_PATTERN.match(symbol):
        raise InvalidSymbolError(f"{raw.strip()!r} is not a valid ticker symbol.")
    return symbol


async def _fetch(call: Callable[[str], T | None], symbol: str) -> T | None:
    loop = asyncio.get_running_loop()
    try:
        return await asyncio.wait_for(
            loop.run_in_executor(_pool, call, symbol), SECTION_TIMEOUT_SECONDS
        )
    except TimeoutError:
        log.warning("analysis.timeout", symbol=symbol, call=getattr(call, "__name__", "?"))
        return None
    except Exception as exc:  # noqa: BLE001 - one section failing must not fail the page
        log.warning("analysis.fetch_failed", symbol=symbol, error=str(exc))
        return None


def _rounded(value: float | None, digits: int = 2) -> float | None:
    return None if value is None else round(value, digits)


def _status(
    values: dict[str, Any], as_of: date | None, source: Literal["live", "stored"] = "live"
) -> s.DataStatus:
    missing = [name for name, value in values.items() if value is None]
    if values and len(missing) == len(values):
        return s.DataStatus(status="unavailable", source="unavailable", missing_fields=missing)
    return s.DataStatus(
        status="partial" if missing else "available",
        source=source,
        as_of=as_of,
        missing_fields=missing,
    )


def _completed(bars: Bars) -> Bars:
    """Indicators use completed days only."""
    if not bars.partial_last:
        return bars
    return Bars(bars.highs[:-1], bars.lows[:-1], bars.closes[:-1], bars.last_date)


def _quote(bars: Bars, profile: Profile | None) -> s.AnalysisQuote:
    price, previous = bars.closes[-1], bars.closes[-2]
    values: dict[str, Any] = {
        "market_cap": profile.market_cap if profile else None,
        "sector": profile.sector if profile else None,
    }
    # An ETF has no market cap or sector; that is not missing data.
    expected = values if profile is None or profile.quote_type == "EQUITY" else {}
    return s.AnalysisQuote(
        price=round(price, 2),
        change_percent=_rounded((price / previous - 1) * 100) if previous else None,
        **values,
        data=_status({"price": price, **expected}, bars.last_date),
    )


def _technicals(bars: Bars) -> s.TechnicalAnalysis:
    done = _completed(bars)
    highs, lows, closes = done.highs, done.lows, done.closes
    atr = ind.atr(highs, lows, closes)
    macd = ind.macd(closes)
    support, resistance = ind.support_resistance(highs, lows, bars.closes[-1])
    averages = s.MovingAverages(
        sma_20=_rounded(ind.sma(closes, 20)),
        sma_50=_rounded(ind.sma(closes, 50)),
        sma_200=_rounded(ind.sma(closes, 200)),
        ema_20=_rounded(ind.ema(closes, 20)),
        ema_50=_rounded(ind.ema(closes, 50)),
        ema_200=_rounded(ind.ema(closes, 200)),
    )
    values: dict[str, Any] = {
        "rsi_14": _rounded(ind.rsi(closes), 1),
        "adx_14": _rounded(ind.adx(highs, lows, closes), 1),
        "atr_14": _rounded(atr),
        "atr_percent": None if atr is None else _rounded(atr / closes[-1] * 100),
        "bollinger_position": _rounded(ind.bollinger_position(closes)),
        "realized_vol_30d": _rounded(ind.realized_vol(closes), 4),
    }
    return s.TechnicalAnalysis(
        trend=ind.trend(closes),
        moving_averages=averages,
        macd=(
            None
            if macd is None
            else s.Macd(
                line=round(macd[0], 3), signal=round(macd[1], 3), histogram=round(macd[2], 3)
            )
        ),
        support=[round(v, 2) for v in support],
        resistance=[round(v, 2) for v in resistance],
        data=_status(
            {**values, "sma_200": averages.sma_200, "macd": macd},
            done.last_date,
        ),
        **values,
    )


def _returns_for(bars: Bars | None, days: int) -> float | None:
    if bars is None:
        return None
    return _rounded(ind.period_return_pct(_completed(bars).closes, days))


def _relative_strength(
    ticker: Bars,
    spy: Bars | None,
    qqq: Bars | None,
    sector_etf: str | None,
    sector: Bars | None,
) -> s.RelativeStrength:
    periods = [
        s.RelativeReturn(
            period=name,
            ticker_return_pct=_returns_for(ticker, days),
            spy_return_pct=_returns_for(spy, days),
            qqq_return_pct=_returns_for(qqq, days),
            sector_etf=sector_etf,
            sector_return_pct=_returns_for(sector, days),
        )
        for name, days in PERIODS
    ]
    values: dict[str, Any] = {"ticker": ticker, "spy": spy, "qqq": qqq}
    if sector_etf:
        values["sector"] = sector
    return s.RelativeStrength(periods=periods, data=_status(values, ticker.last_date))


def _catalysts(dates: EventDates | None, is_equity: bool) -> tuple[list[s.Catalyst], s.DataStatus]:
    if dates is None:
        return [], _status({"earnings": None, "ex_dividend": None}, None)
    items: list[s.Catalyst] = []
    if dates.next_earnings:
        items.append(s.Catalyst(kind="earnings", event_date=dates.next_earnings, label="Earnings"))
    if dates.ex_dividend:
        items.append(
            s.Catalyst(kind="ex_dividend", event_date=dates.ex_dividend, label="Ex-dividend")
        )
    items.sort(key=lambda c: c.event_date)
    missing = ["macro"]  # no free macro-event calendar
    if is_equity and dates.next_earnings is None:
        missing.append("earnings")
    return items, s.DataStatus(
        status="partial", source="live", as_of=date.today(), missing_fields=missing
    )


def _regime(account: Account) -> s.RegimeContext:
    r = account.regime
    known = r.score is not None
    values: dict[str, Any] = {"score": r.score, "spy_price": r.spy_price, "vix": r.vix}
    return s.RegimeContext(
        score=r.score,
        state=r.state,  # type: ignore[arg-type]
        market_down=r.market_down,
        market_mode=r.mode,  # type: ignore[arg-type]
        vix=r.vix,
        vix_percentile=r.iv_rank,
        spy_price=r.spy_price,
        spy_ma200=r.spy_ma200,
        spy_date=date.fromisoformat(r.spy_date) if r.spy_date else None,
        components=r.components,
        layer_split=layer_split(r.state) if known else None,
        data=_status(values, date.today()),
    )


def _volatility(iv: AtmIv | None, history: list[float]) -> s.VolatilityAnalysis:
    rank, percentile = iv_rank.rank_and_percentile(None if iv is None else iv.implied_vol, history)
    return s.VolatilityAnalysis(
        current_iv=None if iv is None else round(iv.implied_vol, 4),
        iv_reference=None if iv is None else "atm_nearest_30d",
        iv_reference_dte=None if iv is None else iv.dte,
        iv_rank=rank,
        iv_percentile=percentile,
        iv_history_days=len(history),
        iv_history_needed=iv_rank.MINIMUM_OBSERVATIONS,
        data=_status({"current_iv": iv}, date.today()),
    )


def _recommendations(
    layer: s.Layer,
    technicals: s.TechnicalAnalysis,
    volatility: s.VolatilityAnalysis,
    strength: s.RelativeStrength,
    regime_state: str,
    market_mode: str | None,
    symbol: str,
    company: Profile | None,
) -> tuple[list[s.StrategyRecommendation], recommend.Status, str | None, list[str]]:
    iv, realized = volatility.current_iv, technicals.realized_vol_30d
    quarter = next(p for p in strength.periods if p.period == "3m")
    mine, spy = quarter.ticker_return_pct, quarter.spy_return_pct
    ranking = recommend.rank(
        layer=layer,
        trend=technicals.trend,
        adx=technicals.adx_14,
        regime_state=regime_state,
        premium_ratio=iv / realized if iv and realized else None,
        relative_points=None if mine is None or spy is None else mine - spy,
        market_mode=market_mode,
        symbol=symbol,
        rsi=technicals.rsi_14,
        macd_histogram=technicals.macd.histogram if technicals.macd else None,
        revenue_growth=company.revenue_growth if company else None,
        profit_margin=company.profit_margin if company else None,
        debt_to_equity=company.debt_to_equity if company else None,
    )
    profile = recommend.PROFILES[layer]
    if market_mode == dt.DOWNTREND and symbol in dt.ALLOWED_UNDERLYINGS:
        profile = replace(
            profile,
            dte_min=dt.DTE_MIN,
            dte_max=dt.DTE_MAX,
            delta_min=dt.DELTA_MIN,
            delta_max=dt.DELTA_MAX,
        )
    setup = s.StrategySetup(
        layer=layer,
        target_dte_min=profile.dte_min,
        target_dte_max=profile.dte_max,
        target_delta_min=profile.delta_min,
        target_delta_max=profile.delta_max,
        iv_rank_minimum=profile.iv_rank_minimum,
        iv_rank_check=(
            "not_verified"
            if volatility.iv_rank is None
            else "met" if volatility.iv_rank > profile.iv_rank_minimum else "not_met"
        ),
    )
    ideas = [
        s.StrategyRecommendation(
            strategy=idea.strategy,
            rank=position,
            match_score=idea.match_score,
            score_coverage=idea.score_coverage,
            availability=idea.availability,  # type: ignore[arg-type]
            rationale=idea.rationale,
            setup=setup,
        )
        for position, idea in enumerate(ranking.ideas, start=1)
    ]
    return ideas, ranking.status, ranking.reason, ranking.context if ideas else []


def _portfolio(
    symbol: str,
    trades: list[Any],
    correlations: dict[str, float | None],
    account: Account,
) -> s.PortfolioCorrelation:
    mine = [t for t in trades if parse_held(t.symbol) == symbol]
    risks = [float(t.risk_amount) for t in mine if t.risk_amount is not None]
    at_risk = round(sum(risks), 2) if risks or not mine else None
    threshold = account.limits.correlation_max
    relationships = [
        s.CorrelationItem(
            held_symbol=held,
            correlation=value,
            status=(
                "unavailable" if value is None else "blocked" if value > threshold else "clear"
            ),
        )
        for held, value in correlations.items()
    ]
    return s.PortfolioCorrelation(
        existing_exposure=s.Exposure(
            open_trades=len(mine),
            capital_at_risk=at_risk,
            equity_pct=(
                _rounded(at_risk / account.equity * 100)
                if at_risk is not None and account.equity > 0
                else None
            ),
            bands=sorted({t.band for t in mine if t.band}),
        ),
        threshold=threshold,
        relationships=relationships,
        data=_status(correlations, date.today()),
    )


def parse_held(symbol: str) -> str:
    """A stored trade symbol in the same form as ``parse_symbol`` returns."""
    return symbol.strip().upper().replace(".", "-")


def _gate(account: Account, entry: g.GateResult) -> s.GateSummary:
    from app.services.trading import master_gate

    master = master_gate(account)
    market: Literal["clear", "blocked", "unknown"] = "clear"
    # BR-010 can come from the ticker alone: in a downtrend most symbols are closed (BR-110).
    if any(r.kind == "block" for r in master.reasons) or any(
        r.rule_id == "BR-010" for r in entry.reasons
    ):
        market = "blocked"
    elif master.reasons:
        market = "unknown"

    enforce = bool(account.settings["enforce_gate"])
    status: Literal["review_only", "paused", "contract_check_required"]
    if any(r.kind == "block" for r in entry.reasons):
        status = "paused" if enforce else "review_only"
    elif entry.reasons:
        status = "review_only"
    else:
        status = "contract_check_required"

    rules = [
        s.RuleStatus(
            rule_id=r.rule_id,
            status="blocked" if r.kind == "block" else "not_evaluated",
            message=r.message,
        )
        for r in entry.reasons
    ]
    failed = {r.rule_id for r in entry.reasons}
    rules += [
        s.RuleStatus(rule_id=rule, status="clear") for rule in entry.checked if rule not in failed
    ]
    skipped: dict[str, str | None] = dict.fromkeys(entry.not_evaluated)
    skipped.update(
        {
            "BR-017": "Needs a specific contract.",
            "BR-018": "Needs a specific contract.",
            "BR-024": "A risk band is set on a trade, not on a ticker.",
        }
    )
    rules += [
        s.RuleStatus(rule_id=rule, status="not_evaluated", message=message)
        for rule, message in skipped.items()
        if rule not in failed
    ]
    return s.GateSummary(
        market_status=market,
        entry_status=status,
        enforce_gate=enforce,
        rules=sorted(rules, key=lambda r: r.rule_id),
    )


def _valuation(
    price: float,
    company: Profile,
    growth: Growth | None,
    aaa: float | None,
    sector_etf: str | None,
    sector_pe: float | None,
    as_of: date,
) -> s.ValuationAnalysis:
    result = val.evaluate(
        price=price,
        eps_ttm=company.eps_ttm,
        growth_rate=growth.rate if growth else None,
        book_value=company.book_value,
        market_cap=company.market_cap,
        revenue=company.revenue,
        aaa_yield=aaa,
        sector_pe=sector_pe,
        one_year_growth=growth is not None and growth.basis == "next_year",
        industry=company.industry,
    )
    target = company.target_price
    return s.ValuationAnalysis(
        status=result.status,
        intrinsic_value=_rounded(result.intrinsic_value),
        gap_pct=result.gap_pct,
        pe=_rounded(result.pe),
        peg=_rounded(result.peg),
        pb=_rounded(result.pb),
        ps=_rounded(result.ps),
        sector_pe=_rounded(sector_pe),
        sector_etf=sector_etf,
        eps_ttm=company.eps_ttm,
        growth_rate=growth.rate if growth else None,
        growth_used=result.growth_used,
        growth_basis=growth.basis if growth else None,  # type: ignore[arg-type]
        aaa_yield=result.aaa_yield,
        aaa_yield_is_default=aaa is None,
        is_relatively_cheap=result.is_relatively_cheap,
        is_relatively_expensive=result.is_relatively_expensive,
        method=result.method,
        roe_pct=result.roe_pct,
        analyst_target=_rounded(target),
        analyst_target_gap_pct=round((target / price - 1) * 100, 1) if target else None,
        analyst_count=company.analyst_count,
        data=_status(
            {
                "eps_ttm": company.eps_ttm,
                "eps_growth": growth,
                "book_value": company.book_value,
                "revenue": company.revenue,
                "sector_pe": sector_pe,
            },
            as_of,
        ),
    )


async def analyze_ticker(
    ctx: Ctx,
    raw_symbol: str,
    *,
    layer: s.Layer | None,
    data: AnalysisData,
    returns: ReturnsProvider,
    positions: PositionDataProvider,
) -> s.TickerAnalysis:
    """Raises ``InvalidSymbolError`` or ``UnknownSymbolError``."""
    symbol = parse_symbol(raw_symbol)
    # History first: an unknown symbol fails before anything else is fetched.
    bars = await _fetch(data.history, symbol)
    if bars is None:
        raise UnknownSymbolError(f"{symbol} is unknown, or its price data is unavailable.")

    trades = await ctx.repo.open_trades(ctx.user_id)
    flags = await ctx.repo.get_symbol_flags(ctx.user_id, [symbol])
    held = sorted({parse_held(t.symbol) for t in trades} - {symbol})
    iv_past = await ctx.repo.iv_history(
        symbol, date.today() - timedelta(days=iv_rank.LOOKBACK_DAYS)
    )

    from app.services.trading import load_account

    # Only load_account touches the database here; the other calls are provider fetches.
    # Two groups: mypy cannot type more than six awaitables in one gather.
    account, (profile, dates, iv), spy, qqq, series = await asyncio.gather(
        load_account(ctx, positions),
        asyncio.gather(
            _fetch(data.profile, symbol),
            _fetch(data.dates, symbol),
            _fetch(partial(data.atm_iv, price=bars.closes[-1]), symbol),
        ),
        _fetch(data.history, "SPY"),
        _fetch(data.history, "QQQ"),
        asyncio.gather(*(_fetch(returns, x) for x in ([symbol, *held] if held else []))),
    )
    sector_etf = SECTOR_ETFS.get(profile.sector) if profile and profile.sector else None
    sector = await _fetch(data.history, sector_etf) if sector_etf else None
    valuation = None
    if profile and profile.quote_type == "EQUITY":
        growth, aaa, sector_pe = await asyncio.gather(
            _fetch(data.growth, symbol),
            _fetch(lambda _: data.aaa_yield(), symbol),
            _fetch(data.sector_pe, sector_etf) if sector_etf else asyncio.sleep(0, None),
        )
        valuation = _valuation(
            bars.closes[-1], profile, growth, aaa, sector_etf, sector_pe, bars.last_date
        )

    correlations = (
        correlations_with_held(symbol, dict(zip([symbol, *held], series)), held) if held else {}
    )
    quote_type = profile.quote_type if profile else None
    is_equity = quote_type == "EQUITY"
    market_cap = profile.market_cap if profile else None
    used_layer: s.Layer = (
        "base"
        if account.regime.mode == dt.DOWNTREND and symbol in dt.ALLOWED_UNDERLYINGS
        else layer
        or (
            "growth"
            if is_equity and market_cap is not None and market_cap <= g.BASE_MARKET_CAP_MIN
            else "base"
        )
    )
    entry = g.evaluate_entry(
        regime=account.regime,
        equity=account.equity,
        min_equity=account.settings["min_equity"],
        symbol_data=g.SymbolData(
            symbol=symbol,
            fetched=profile is not None,
            quote_type=quote_type,
            market_cap=market_cap,
            next_earnings=dates.next_earnings if dates else None,
        ),
        trade_type="stock",
        layer=used_layer,
        news_flag=bool(flags.get(symbol, {}).get("news_flag", False)),
        today=date.today(),
        assignment_alarms=account.assignment_alarms,
        capital_at_risk=account.capital_at_risk,
        limits=account.limits,
        correlations=correlations,
    )
    catalysts, catalysts_data = _catalysts(dates, is_equity)
    technicals = _technicals(bars)
    volatility = _volatility(iv, iv_past)
    strength = _relative_strength(bars, spy, qqq, sector_etf, sector)
    ideas, ideas_status, ideas_reason, ideas_context = _recommendations(
        used_layer,
        technicals,
        volatility,
        strength,
        account.regime.state,
        account.regime.mode,
        symbol,
        profile,
    )
    return s.TickerAnalysis(
        symbol=symbol,
        company_name=profile.name if profile else None,
        analyzed_at=datetime.now(timezone.utc),
        layer=used_layer,
        quote=_quote(bars, profile),
        regime=_regime(account),
        technicals=technicals,
        volatility=volatility,
        relative_strength=strength,
        valuation=valuation,
        portfolio_correlation=_portfolio(symbol, trades, correlations, account),
        catalysts=catalysts,
        catalysts_data=catalysts_data,
        gate=_gate(account, entry),
        recommendations=ideas,
        recommendations_status=ideas_status,
        recommendations_reason=ideas_reason,
        recommendations_context=ideas_context,
    )
