"""Glue between the pure rules (``app.domain``), live data, and one user's settings and trades."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from fastapi.concurrency import run_in_threadpool

from app.api.deps import Ctx
from app.domain import downtrend as dt
from app.domain import gate as g
from app.domain.correlation import correlations_with_held
from app.domain.regime_score import RegimeScore
from app.domain.thresholds import DEFAULTS, Thresholds, resolve
from app.services import regime_service
from app.services.position_data import PositionDataProvider
from app.services.positions import assignment_alarm_count, evaluate_open_positions
from app.services.returns_data import ReturnsProvider
from app.services.symbol_data import SymbolDataProvider


@dataclass
class Account:
    settings: dict[str, Any]
    regime: RegimeScore
    equity: float
    # Open trades with an assignment alarm (BR-011); None = could not be verified.
    assignment_alarms: int | None = None
    # Capital at risk in open trades (BR-081).
    capital_at_risk: float = 0.0
    # The user's rule thresholds (defaults plus their changes).
    limits: Thresholds = DEFAULTS


async def load_account(ctx: Ctx, position_provider: PositionDataProvider | None = None) -> Account:
    """The user's settings, their (weighted) regime score, and current equity.

    With a ``position_provider`` it also counts open positions with an assignment alarm so the
    gate can apply BR-011.
    """
    settings = await ctx.repo.get_settings(ctx.user_id)
    regime = await run_in_threadpool(regime_service.current_regime, settings["regime_weights"])
    equity = settings["account_size"] + await ctx.repo.realized_pnl(ctx.user_id)
    limits = resolve(settings.get("thresholds"))
    alarms: int | None = None
    if position_provider is not None:
        alerts = await evaluate_open_positions(ctx, position_provider, regime.score, limits)
        alarms = assignment_alarm_count(alerts)
    return Account(
        settings=settings,
        regime=regime,
        equity=round(equity, 2),
        assignment_alarms=alarms,
        capital_at_risk=await ctx.repo.open_committed(ctx.user_id),
        limits=limits,
    )


def master_gate(account: Account) -> g.GateResult:
    return g.evaluate_master(
        account.regime,
        equity=account.equity,
        min_equity=account.settings["min_equity"],
        assignment_alarms=account.assignment_alarms,
        capital_at_risk=account.capital_at_risk,
        limits=account.limits,
    )


async def entry_gate(
    ctx: Ctx,
    account: Account,
    provider: SymbolDataProvider,
    *,
    symbol: str,
    trade_type: str,
    layer: str | None,
    strike: float | None,
    expiry: date | None,
    returns: ReturnsProvider,
    band: str | None = None,
    positions: PositionDataProvider,
    direction: str = "short",
    long_strike: float | None = None,
    credit: float | None = None,
    strategy: str | None = None,
) -> g.GateResult:
    """Full gate for a new entry (master + symbol + layer lock + correlation)."""
    option_type = trade_type if trade_type in ("call", "put") else None
    data = await run_in_threadpool(
        provider,
        symbol,
        trade_type=trade_type,
        strike=strike,
        expiry=expiry,
        option_type=option_type,
    )
    flags = await ctx.repo.get_symbol_flags(ctx.user_id, [symbol])
    news_flag = bool(flags.get(symbol.upper(), {}).get("news_flag", False))
    correlations = await _correlations(ctx, returns, symbol.upper())
    candidate = dt.Candidate(
        symbol=symbol,
        trade_type=trade_type,
        direction=direction,
        strike=strike,
        long_strike=long_strike,
        expiry=expiry,
        credit=credit,
        strategy=strategy,
        layer=layer,
        delta=await _short_delta(account, positions, symbol, trade_type, strike, expiry),
    )
    return g.evaluate_entry(
        regime=account.regime,
        equity=account.equity,
        min_equity=account.settings["min_equity"],
        symbol_data=data,
        trade_type=trade_type,
        layer=layer,
        news_flag=news_flag,
        today=date.today(),
        assignment_alarms=account.assignment_alarms,
        capital_at_risk=account.capital_at_risk,
        limits=account.limits,
        correlations=correlations,
        band=band,
        candidate=candidate,
    )


async def _short_delta(
    account: Account,
    positions: PositionDataProvider,
    symbol: str,
    trade_type: str,
    strike: float | None,
    expiry: date | None,
) -> float | None:
    """The short leg's delta, fetched only when the downtrend rules need it (BR-114)."""
    if account.regime.mode != dt.DOWNTREND or trade_type != "call" or not (strike and expiry):
        return None
    market = await run_in_threadpool(
        positions, symbol, trade_type=trade_type, strike=strike, expiry=expiry
    )
    return market.delta if market.available else None


async def open_bearish_risk(ctx: Ctx) -> float:
    """Capital at risk in open call credit spreads (BR-115)."""
    return sum(
        float(t.risk_amount or 0)
        for t in await ctx.repo.open_trades(ctx.user_id)
        if t.trade_type == "call" and t.direction == "short" and t.long_strike is not None
    )


async def _correlations(
    ctx: Ctx, returns: ReturnsProvider, candidate: str
) -> dict[str, float | None]:
    """Correlation of the candidate with each distinct open position (BR-013)."""
    held = sorted({t.symbol.upper() for t in await ctx.repo.open_trades(ctx.user_id)} - {candidate})
    if not held:
        return {}
    series = {s: await run_in_threadpool(returns, s) for s in [candidate, *held]}
    return correlations_with_held(candidate, series, held)


async def log_gate_decision(
    ctx: Ctx, symbol: str, result: g.GateResult, details: dict[str, Any]
) -> None:
    """Write the decision to the append-only signal log (BR-061): one row per blocking rule."""
    if result.clear:
        await ctx.repo.log_signal(
            ctx.user_id,
            kind="gate",
            decision="allowed",
            symbol=symbol,
            message="All Do-Not-Trade rules passed.",
            details={**details, "checked": result.checked, "not_evaluated": result.not_evaluated},
        )
        return
    for reason in result.reasons:
        await ctx.repo.log_signal(
            ctx.user_id,
            kind="gate",
            decision="blocked",
            symbol=symbol,
            rule_id=reason.rule_id,
            message=reason.message,
            details={**details, "reason_kind": reason.kind},
        )
