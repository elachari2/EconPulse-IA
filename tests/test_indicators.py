import pandas as pd
import pytest

from econpulse.intelligence.indicators import (
    IndicatorParameters,
    calculate_technical_indicators,
    filter_market_dates,
)


def make_market(closes):
    return pd.DataFrame({
        "symbol": ["AAPL"] * len(closes),
        "date": pd.date_range("2026-01-01", periods=len(closes), freq="D").strftime("%Y-%m-%dT00:00:00Z"),
        "close": closes,
        "interval": ["1d"] * len(closes),
    })


def test_sma_20_known_series():
    frame = make_market([100.0] * 19 + [120.0])
    result = calculate_technical_indicators(frame)

    assert pd.isna(result.iloc[18]["sma_20"])
    assert result.iloc[19]["sma_20"] == pytest.approx(101.0)


def test_sma_50_requires_full_history():
    result = calculate_technical_indicators(make_market([100.0] * 49))
    assert pd.isna(result.iloc[-1]["sma_50"])

    result = calculate_technical_indicators(make_market([100.0] * 50))
    assert result.iloc[-1]["sma_50"] == pytest.approx(100.0)


def test_ema_20_known_series():
    result = calculate_technical_indicators(make_market([100.0] * 20))
    assert result.iloc[19]["ema_20"] == pytest.approx(100.0)


def test_daily_return_is_point_in_time():
    result = calculate_technical_indicators(make_market([100.0, 110.0, 99.0]))
    assert pd.isna(result.iloc[0]["daily_return"])
    assert result.iloc[1]["daily_return"] == pytest.approx(0.10)
    assert result.iloc[2]["daily_return"] == pytest.approx(-0.10)


def test_rsi_monotonic_up_series():
    result = calculate_technical_indicators(make_market([100.0 + index for index in range(30)]))
    assert result.iloc[-1]["rsi_14"] == pytest.approx(100.0)


def test_macd_and_ema_values_are_present():
    result = calculate_technical_indicators(make_market([100.0 + index * 0.5 for index in range(40)]))
    assert pd.notna(result.iloc[-1]["macd"])
    assert pd.notna(result.iloc[-1]["macd_signal"])
    assert pd.notna(result.iloc[-1]["macd_histogram"])


def test_historical_volatility_requires_twenty_returns():
    closes = [100.0 + (index % 5) for index in range(22)]
    result = calculate_technical_indicators(make_market(closes))
    assert pd.isna(result.iloc[19]["historical_volatility"])
    assert pd.notna(result.iloc[-1]["historical_volatility"])
    assert result.iloc[-1]["historical_volatility"] >= 0


def test_missing_dates_are_removed_and_series_is_sorted():
    frame = pd.DataFrame({
        "symbol": ["AAPL", "AAPL", "AAPL"],
        "date": ["2026-01-03", "invalid", "2026-01-01"],
        "close": [103.0, 999.0, 101.0],
        "interval": ["1d"] * 3,
    })
    result = calculate_technical_indicators(frame)
    assert len(result) == 2
    assert result["date"].tolist()[0].startswith("2026-01-01")


def test_period_filter_keeps_full_history_for_indicators():
    frame = make_market([100.0 + index for index in range(100)])
    indicators = calculate_technical_indicators(frame)
    filtered = filter_market_dates(
        indicators,
        pd.Timestamp("2026-03-20").date(),
        pd.Timestamp("2026-04-10").date(),
    )

    assert len(filtered) > 0
    assert pd.notna(filtered.iloc[0]["sma_50"])
