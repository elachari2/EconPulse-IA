from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pandas as pd


@dataclass(frozen=True)
class IndicatorParameters:
    sma_short: int = 20
    sma_long: int = 50
    ema_short: int = 20
    rsi_period: int = 14
    macd_fast: int = 12
    macd_slow: int = 26
    macd_signal: int = 9
    volatility_window: int = 20
    trading_days: int = 252


def calculate_technical_indicators(
    market: pd.DataFrame,
    parameters: IndicatorParameters | None = None,
) -> pd.DataFrame:
    """Calculate indicators chronologically without using future observations."""
    parameters = parameters or IndicatorParameters()
    if market.empty:
        return market.copy()

    required = {"symbol", "date", "close"}
    missing = required.difference(market.columns)
    if missing:
        raise ValueError(f"Missing OHLCV columns: {', '.join(sorted(missing))}")

    frame = market.copy()
    frame["date"] = pd.to_datetime(frame["date"], utc=True, errors="coerce")
    frame["close"] = pd.to_numeric(frame["close"], errors="coerce")
    frame = frame.dropna(subset=["date", "close"])
    frame = frame.sort_values(["symbol", "date"]).reset_index(drop=True)
    if frame.empty:
        return frame

    frame["daily_return"] = frame.groupby("symbol", sort=False)["close"].pct_change()
    frame["sma_20"] = frame.groupby("symbol", sort=False)["close"].transform(
        lambda values: values.rolling(parameters.sma_short, min_periods=parameters.sma_short).mean()
    )
    frame["sma_50"] = frame.groupby("symbol", sort=False)["close"].transform(
        lambda values: values.rolling(parameters.sma_long, min_periods=parameters.sma_long).mean()
    )
    frame["ema_20"] = frame.groupby("symbol", sort=False)["close"].transform(
        lambda values: values.ewm(span=parameters.ema_short, adjust=False, min_periods=parameters.ema_short).mean()
    )

    def calculate_rsi(values: pd.Series) -> pd.Series:
        delta = values.diff()
        gain = delta.where(delta > 0, 0.0)
        loss = -delta.where(delta < 0, 0.0)
        average_gain = gain.ewm(
            alpha=1 / parameters.rsi_period,
            adjust=False,
            min_periods=parameters.rsi_period,
        ).mean()
        average_loss = loss.ewm(
            alpha=1 / parameters.rsi_period,
            adjust=False,
            min_periods=parameters.rsi_period,
        ).mean()
        relative_strength = average_gain / average_loss.replace(0, float("nan"))
        rsi = 100 - (100 / (1 + relative_strength))
        rsi = rsi.mask(average_loss == 0, 100)
        rsi = rsi.mask((average_gain == 0) & (average_loss == 0), 50)
        return rsi

    frame["rsi_14"] = frame.groupby("symbol", sort=False)["close"].transform(calculate_rsi)

    ema_fast = frame.groupby("symbol", sort=False)["close"].transform(
        lambda values: values.ewm(span=parameters.macd_fast, adjust=False).mean()
    )
    ema_slow = frame.groupby("symbol", sort=False)["close"].transform(
        lambda values: values.ewm(span=parameters.macd_slow, adjust=False).mean()
    )
    frame["macd"] = ema_fast - ema_slow
    frame["macd_signal"] = frame.groupby("symbol", sort=False)["macd"].transform(
        lambda values: values.ewm(span=parameters.macd_signal, adjust=False).mean()
    )
    frame["macd_histogram"] = frame["macd"] - frame["macd_signal"]
    frame["historical_volatility"] = frame.groupby("symbol", sort=False)["daily_return"].transform(
        lambda values: values.rolling(
            parameters.volatility_window,
            min_periods=parameters.volatility_window,
        ).std(ddof=1)
        * (parameters.trading_days ** 0.5)
    )
    frame["date"] = frame["date"].dt.strftime("%Y-%m-%dT00:00:00Z")
    return frame


def filter_market_dates(
    frame: pd.DataFrame,
    start_date: date | None = None,
    end_date: date | None = None,
) -> pd.DataFrame:
    if frame.empty:
        return frame
    result = frame.copy()
    dates = pd.to_datetime(result["date"], utc=True, errors="coerce")
    if start_date:
        result = result[dates >= pd.Timestamp(start_date, tz="UTC")]
        dates = pd.to_datetime(result["date"], utc=True, errors="coerce")
    if end_date:
        result = result[dates <= pd.Timestamp(end_date, tz="UTC")]
    return result
