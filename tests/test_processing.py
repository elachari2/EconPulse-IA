import pandas as pd

from econpulse.processing.cleaner import clean_market, clean_news
from econpulse.processing.deduplicator import deduplicate_news
from econpulse.processing.metadata import build_metadata


def test_clean_news_removes_html_without_deduplicating():
    frame = pd.DataFrame([
        {
            "title": "<b> Apple  update </b>",
            "url": "https://example.com/a",
            "published_at": "2026-01-01",
            "description": None,
            "content": None,
        },
        {
            "title": "<b> Apple  update </b>",
            "url": "https://example.com/a",
            "published_at": "2026-01-02",
            "description": None,
            "content": None,
        },
    ])

    cleaned = clean_news(frame)

    assert len(cleaned) == 2
    assert set(cleaned["title"]) == {"Apple update"}


def test_clean_market_normalizes_values():
    frame = pd.DataFrame([{
        "symbol": " aapl ",
        "date": "2026-01-01",
        "open": "100",
        "high": "101",
        "low": "99",
        "close": "100.5",
        "adj_close": "100.5",
        "volume": "1000",
        "interval": "1d",
    }])

    cleaned = clean_market(frame)

    assert cleaned.iloc[0]["symbol"] == "AAPL"
    assert cleaned.iloc[0]["close"] == 100.5


def test_deduplicator_associates_symbol_and_sector():
    news = pd.DataFrame([{
        "provider_id": "1",
        "title": "Apple announces results",
        "description": None,
        "url": "https://example.com/apple",
        "published_at": pd.Timestamp("2026-01-01", tz="UTC"),
        "query": "Apple",
    }])
    metadata = build_metadata(["AAPL"])

    deduplicated = deduplicate_news(news, metadata, ["AAPL"])

    assert deduplicated.iloc[0]["symbol"] == "AAPL"
    assert deduplicated.iloc[0]["sector"] == "Technology"


def test_clean_news_identifies_invalid_url():
    frame = pd.DataFrame([{
        "title": "Apple update",
        "url": "not-a-url",
        "published_at": "2026-01-01",
    }])

    cleaned = clean_news(frame)

    assert cleaned.iloc[0]["quality_status"] == "invalid"
    assert "url" in cleaned.iloc[0]["invalid_fields"]


def test_clean_market_identifies_ohlc_anomaly():
    frame = pd.DataFrame([{
        "symbol": "AAPL",
        "date": "2026-01-01",
        "open": "100",
        "high": "90",
        "low": "95",
        "close": "98",
        "adj_close": "98",
        "volume": "-1",
        "interval": "1d",
    }])

    cleaned = clean_market(frame)

    assert cleaned.iloc[0]["quality_status"] == "invalid"
    assert "high_below_low" in cleaned.iloc[0]["invalid_fields"]
    assert "negative_volume" in cleaned.iloc[0]["invalid_fields"]


def test_clean_news_identifies_missing_fields():
    frame = pd.DataFrame([{
        "title": None,
        "url": None,
        "published_at": None,
    }])

    cleaned = clean_news(frame)

    assert cleaned.iloc[0]["quality_status"] == "invalid"
    assert {"title", "url", "published_at"} <= set(
        cleaned.iloc[0]["invalid_fields"].split(",")
    )


def test_clean_market_identifies_missing_values():
    frame = pd.DataFrame([{
        "symbol": "AAPL",
        "date": "malformed-date",
        "open": None,
        "high": None,
        "low": None,
        "close": None,
        "volume": None,
        "interval": "1d",
    }])

    cleaned = clean_market(frame)

    assert cleaned.iloc[0]["quality_status"] == "invalid"
    assert "date" in cleaned.iloc[0]["invalid_fields"]
    assert "close" in cleaned.iloc[0]["invalid_fields"]


def test_clean_market_rejects_close_outside_ohlc_range():
    frame = pd.DataFrame([{
        "symbol": "AAPL",
        "date": "2026-01-01",
        "open": "100",
        "high": "105",
        "low": "99",
        "close": "106",
        "adj_close": "106",
        "volume": "1000",
        "interval": "1d",
    }])

    cleaned = clean_market(frame)

    assert cleaned.iloc[0]["quality_status"] == "invalid"
    assert "high_below_close" in cleaned.iloc[0]["invalid_fields"]
