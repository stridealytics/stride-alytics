import pandas as pd

_MARKET_CAP_COLUMNS = ("Market Cap", "market_cap")
_BAND_A_B_CAP = 10_000_000_000  # Band A/B require > $10 B market cap
_BAND_C_CAP = 5_000_000_000  # Band C requires > $5 B market cap


def _market_cap(row) -> float | None:
    """Return market cap as a float, or None when the column is absent or not a number."""
    for col in _MARKET_CAP_COLUMNS:
        if col in row.index:
            val = pd.to_numeric(row[col], errors="coerce")
            return None if pd.isna(val) else float(val)
    return None


def assign_band(row) -> str:
    """Assign a band (A–E) based on Option Score, capped by market cap when available.

    Bands A and B require a market cap above $10 B (BR-019 — Base layer minimum). Band C
    requires > $5 B. When market cap is absent the score-only band is kept so the pipeline
    degrades gracefully on data sources that omit the column.
    """
    score = row["Option Score"]

    if score >= 8:
        band = "A"
    elif score >= 6:
        band = "B"
    elif score >= 4:
        band = "C"
    elif score >= 2:
        band = "D"
    else:
        band = "E"

    cap = _market_cap(row)
    if cap is not None:
        if cap < _BAND_C_CAP and band in ("A", "B", "C"):
            band = "D"
        elif cap < _BAND_A_B_CAP and band in ("A", "B"):
            band = "C"

    return band


def compute_bands(df: pd.DataFrame) -> pd.DataFrame:
    """
    Compute letter bands (A–E) for each ticker based on Option Score and market cap.

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame with an 'Option Score' column. 'Market Cap' is optional; when present
        it caps Band A/B at > $10 B and Band C at > $5 B.

    Returns
    -------
    pd.DataFrame
        DataFrame with added 'Band' column.
    """
    if df.empty:
        return df

    df = df.copy()
    df["Band"] = df.apply(assign_band, axis=1)
    return df
