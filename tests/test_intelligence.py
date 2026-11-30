import pandas as pd

from econpulse.intelligence.intelligence import (
    CompanySectorIntelligenceService,
    sentiment_score,
)


class IntelligenceStore:
    def read_metadata(self):
        return pd.DataFrame([
            {"symbol": "AAPL", "name": "Apple Inc.", "sector": "Technology", "industry": "Consumer Electronics"},
            {"symbol": "MSFT", "name": "Microsoft", "sector": "Technology", "industry": "Software"},
        ])

    def read_news(self):
        return pd.DataFrame([
            {
                "fingerprint": "1",
                "title": "Apple earnings",
                "published_at": "2026-01-01T00:00:00Z",
                "symbol": "AAPL",
                "query": "AAPL",
                "sentiment_label": "positive",
                "sentiment_confidence": 0.8,
            },
            {
                "fingerprint": "2",
                "title": "Microsoft update",
                "published_at": "2026-01-02T00:00:00Z",
                "symbol": "MSFT",
                "query": "MSFT",
                "sentiment_label": "neutral",
                "sentiment_confidence": 0.5,
            },
            {
                "fingerprint": "3",
                "title": "Apple lawsuit",
                "published_at": "2026-01-03T00:00:00Z",
                "symbol": "AAPL",
                "query": "AAPL",
                "sentiment_label": "negative",
                "sentiment_confidence": 0.6,
            },
        ])

    def read_financial_events(self, category=None, symbol=None, sector=None, importance=None, start_date=None, end_date=None, search=None):
        rows = [
            {"article_id": "1", "symbol": "AAPL", "sector": "Technology", "event_type": "Earnings", "importance": "High"},
            {"article_id": "2", "symbol": "MSFT", "sector": "Technology", "event_type": "Partnership", "importance": "Medium"},
        ]
        frame = pd.DataFrame(rows)
        if symbol:
            frame = frame.loc[frame["symbol"] == symbol]
        if sector:
            frame = frame.loc[frame["sector"] == sector]
        if category:
            frame = frame.loc[frame["event_type"] == category]
        return frame

    def read_market(self, symbol=None):
        if symbol is None:
            return pd.DataFrame()
        return pd.DataFrame([
            {"symbol": symbol, "date": "2026-01-01T00:00:00Z", "close": 100.0, "interval": "1d"},
            {"symbol": symbol, "date": "2026-01-02T00:00:00Z", "close": 101.0, "interval": "1d"},
        ])

    def read_market_indicators(self, symbol, start_date=None, end_date=None):
        return pd.DataFrame([
            {
                "symbol": symbol,
                "date": "2026-01-01T00:00:00Z",
                "close": 100.0,
                "daily_return": None,
                "sma_20": None,
                "sma_50": None,
                "ema_20": None,
                "rsi_14": None,
                "macd": 0.0,
                "historical_volatility": None,
            },
            {
                "symbol": symbol,
                "date": "2026-01-02T00:00:00Z",
                "close": 101.0,
                "daily_return": 0.01,
                "sma_20": 100.5,
                "sma_50": None,
                "ema_20": 100.5,
                "rsi_14": 55.0,
                "macd": 0.2,
                "historical_volatility": None,
            },
        ])


def test_sentiment_score_normalization():
    assert sentiment_score("positive", 0.8) == 0.8
    assert sentiment_score("negative", 0.6) == -0.6
    assert sentiment_score("neutral", 0.9) == 0.0
    assert sentiment_score(None, 0.5) is None


def test_company_aggregation():
    service = CompanySectorIntelligenceService(IntelligenceStore())
    result = service.company_overview("AAPL")

    assert result["profile"]["name"] == "Apple Inc."
    assert result["news_count"] == 2
    assert result["sentiment"]["analyzed_news"] == 2
    assert result["sentiment"]["positive"] == 1
    assert result["sentiment"]["negative"] == 1
    assert result["sentiment"]["average_score"] == 0.1
    assert result["technical"]["latest_close"] == 101.0


def test_sector_aggregation_and_comparison():
    service = CompanySectorIntelligenceService(IntelligenceStore())
    result = service.sector_overview("Technology")

    assert result["company_count"] == 2
    assert result["news_count"] == 3
    assert len(result["companies"]) == 2
    assert {item["symbol"] for item in result["companies"]} == {"AAPL", "MSFT"}


def test_empty_dataset_returns_no_data():
    class EmptyStore(IntelligenceStore):
        def read_news(self):
            return pd.DataFrame()

    service = CompanySectorIntelligenceService(EmptyStore())
    result = service.company_overview("AAPL")

    assert result["news_count"] == 0
    assert result["sentiment"]["status"] == "no_data"
