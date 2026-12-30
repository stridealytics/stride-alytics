"""Main API v1 router — aggregates all endpoint routers.

Single source of truth for the public URL surface. To add a new resource:
1. Create ``app/api/v1/endpoints/<name>.py`` exposing ``router``.
2. Create ``app/api/v1/schemas/<name>.py`` with Pydantic models.
3. Create ``app/services/<name>.py`` with business logic (no HTTP).
4. Register the endpoint router below with the correct ``prefix`` and ``tags``.
5. Re‑export the schemas and services from their respective ``__init__.py``.
"""

from typing import Any

from fastapi import APIRouter

from app.ai.router import router as ai_router
from app.api.v1.endpoints import (
    alerts,
    analysis,
    analytics,
    auth,
    daily_picks,
    dashboard,
    gate,
    greeks,
    logs,
    market,
    options,
    paper,
    picks,
    pipeline,
    portfolio,
    regime,
    scenarios,
    screener,
    settings,
    sizing,
    strategy_matrix,
    symbols,
    trades,
    watchlists,
)

router = APIRouter(prefix="/api/v1")

router.include_router(auth.router, prefix="/auth", tags=["auth"])
router.include_router(market.router, prefix="/market", tags=["market"])
router.include_router(screener.router, prefix="/screener", tags=["screener"])
router.include_router(greeks.router, prefix="/greeks", tags=["greeks"])
router.include_router(regime.router, prefix="/regime", tags=["regime"])
router.include_router(portfolio.router, prefix="/portfolio", tags=["portfolio"])
router.include_router(trades.router, prefix="/trades", tags=["trades"])
router.include_router(watchlists.router, prefix="/watchlists", tags=["watchlists"])
router.include_router(settings.router, prefix="/settings", tags=["settings"])
router.include_router(logs.router, prefix="/logs", tags=["logs"])
router.include_router(gate.router, prefix="/gate", tags=["gate"])
router.include_router(sizing.router, prefix="/sizing", tags=["sizing"])
router.include_router(symbols.router, prefix="/symbols", tags=["symbols"])
router.include_router(alerts.router, prefix="/alerts", tags=["alerts"])
router.include_router(picks.router, prefix="/picks", tags=["picks"])
router.include_router(daily_picks.router, prefix="/daily-picks", tags=["daily picks"])
router.include_router(paper.router, prefix="/paper", tags=["paper"])
router.include_router(pipeline.router, prefix="/pipeline", tags=["pipeline"])
router.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"])
router.include_router(scenarios.router, prefix="/scenarios", tags=["scenarios"])
router.include_router(strategy_matrix.router, prefix="/strategy-matrix", tags=["strategy"])
router.include_router(options.router, prefix="/options", tags=["options"])
router.include_router(analytics.router, prefix="/analytics", tags=["analytics"])
router.include_router(analysis.router, prefix="/analysis", tags=["analysis"])
router.include_router(ai_router, prefix="/ai", tags=["ai"])


@router.get("/health", tags=["health"])
async def health() -> dict[str, Any]:
    """Liveness probe for the API surface."""
    return {"success": True, "data": {"status": "ok"}}
