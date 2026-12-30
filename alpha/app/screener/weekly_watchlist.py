import pandas as pd


def _trend_direction(text: str) -> str:
    """'bull', 'bear' or '' from either trend format.

    The CSV says "... (Bullish)" / "... (Bearish)"; live yfinance data says
    "Above 20 / Below 50 / Above 200". All Above is bullish, all Below is bearish, a mix is neither.
    """
    if "bull" in text:
        return "bull"
    if "bear" in text:
        return "bear"
    above, below = text.count("above"), text.count("below")
    if above and not below:
        return "bull"
    if below and not above:
        return "bear"
    return ""


def _compute_strategy_tag(row, regime_state: str | None = None) -> str:
    """Compute strategy tag for a single row based on IV rank, trend, and market regime.

    When regime_state is ``DEFENSIVE`` the more aggressive undefined-risk strategies are
    replaced with defined-risk alternatives or a hold signal, matching BR-103/BR-104.
    A missing IV rank (e.g. under a year of history) is "No Clear Setup".
    """
    iv_rank = pd.to_numeric(row.get("IV Rank (1y)"), errors="coerce")
    raw_trend = row.get("Trend (Above/Below 20/50/200 EMA)")
    trend = "" if raw_trend is None or pd.isna(raw_trend) else str(raw_trend).lower()
    direction = _trend_direction(trend)
    defensive = str(regime_state or "").upper() == "DEFENSIVE"

    if pd.isna(iv_rank):
        return "Wait — market is DEFENSIVE" if defensive else "No Clear Setup"

    if iv_rank >= 50:
        if direction == "bull":
            return "Short Put / Bull Put Spread"
        if direction == "bear":
            # In DEFENSIVE, drop the undefined-risk Iron Condor half
            return "Bear Call Spread" if defensive else "Bear Call Spread / Iron Condor"
        return "Bull Put Spread only" if defensive else "Iron Condor"

    if iv_rank <= 30:
        if direction == "bull":
            return "Bull Call Debit Spread / Call Calendar"
        if direction == "bear":
            return "Bear Put Debit Spread / Put Calendar"
        return "Wait — market is DEFENSIVE" if defensive else "Straddle / Strangle / Calendar"

    # "Range" is a mixed trend (ALPHA_BUSINESS_LOGIC.md), e.g. "Above 20 / Below 50 / Above 200".
    if trend and not direction:
        return "Bull Put Spread only" if defensive else "Iron Condor / Butterfly"

    return "Wait — market is DEFENSIVE" if defensive else "No Clear Setup"


def compute_strategy_for_all(df: pd.DataFrame, regime_state: str | None = None) -> pd.DataFrame:
    """
    Compute strategy tags for all tickers in the DataFrame.

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame with IV Rank (1y), Trend (Above/Below 20/50/200 EMA), etc.
    regime_state : str or None
        Latest market regime state (e.g. ``"DEFENSIVE"``). Suppresses aggressive
        undefined-risk strategies when DEFENSIVE (BR-103/BR-104).

    Returns
    -------
    pd.DataFrame
        DataFrame with added 'Strategy Tag' column.
    """
    if df.empty:
        return df

    df = df.copy()
    df["Strategy Tag"] = df.apply(lambda r: _compute_strategy_tag(r, regime_state), axis=1)
    return df


def weekly_watchlist(df: pd.DataFrame, regime_state: str | None = None) -> pd.DataFrame:
    """
    Generate a weekly watchlist from scored data, applying strategy tags
    based on IV rank, trend, and current market regime.

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame with Option Score, IV Rank (1y), Trend, etc.
    regime_state : str or None
        Latest market regime state passed through to strategy tag computation.

    Returns
    -------
    pd.DataFrame
        Weekly watchlist with Strategy Tag and Sector columns.
    """
    if df.empty:
        return df

    today = pd.Timestamp.today()

    # An unknown earnings date cannot pass the 14-day buffer, so those tickers are left out.
    # Say so, so a data gap is not mistaken for an earnings conflict.
    unknown = int(((df["Option Score"] >= 6) & df["Next Earnings Date"].isna()).sum())
    if unknown:
        print(
            f"[INFO] {unknown} ticker(s) scoring 6+ left off the watchlist: earnings date unknown."
        )

    weekly = df[
        (df["Option Score"] >= 5) & (df["Next Earnings Date"] > today + pd.Timedelta(days=14))
    ].copy()

    if weekly.empty:
        return weekly

    weekly["Strategy Tag"] = weekly.apply(lambda r: _compute_strategy_tag(r, regime_state), axis=1)

    if "Sector" not in weekly.columns:
        weekly["Sector"] = None

    # Normalize date column to "Date"
    if "date" in weekly.columns and "Date" not in weekly.columns:
        weekly = weekly.rename(columns={"date": "Date"})
    elif "Date" not in weekly.columns:
        weekly["Date"] = today

    return weekly[
        [
            "Ticker",
            "Date",
            "Sector",
            "Price",
            "Option Score",
            "IV Rank (1y)",
            "IV 30d",
            "Next Earnings Date",
            "Trend (Above/Below 20/50/200 EMA)",
            "Strategy Tag",
        ]
    ].rename(columns={"Trend (Above/Below 20/50/200 EMA)": "Trend"})
