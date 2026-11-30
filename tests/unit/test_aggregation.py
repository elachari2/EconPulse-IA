import pytest
from econpulse.intelligence.aggregation import DataAggregationService
from econpulse.storage.postgres import PostgresStorage

@pytest.fixture
def mock_storage(monkeypatch):
    class MockStorage:
        def get_news_sentiment(self, *args, **kwargs):
            return [{"sentiment": "positive", "score": 0.8}]
        def get_events(self, *args, **kwargs):
            return [{"category": "earnings", "importance": "high"}]
        def get_technical_indicators(self, *args, **kwargs):
            return [{"sma20": 1.2, "rsi14": 55}]
        def get_company_intel(self, *args, **kwargs):
            return {"trend": "upward"}
        def get_sector_intel(self, *args, **kwargs):
            return {"trend": "stable"}
    return MockStorage()

def test_aggregation_collects_all(mock_storage):
    service = DataAggregationService(storage=mock_storage)
    agg = service.aggregate(scope_type="company", identifier="AAPL")
    # Verify that aggregation includes each section
    assert "news_sentiment" in agg
    assert "events" in agg
    assert "technical_indicators" in agg
    assert "company_intelligence" in agg
    # Simple sanity checks on returned data shapes
    assert isinstance(agg["news_sentiment"], list)
    assert isinstance(agg["events"], list)
    assert isinstance(agg["technical_indicators"], list)
    assert isinstance(agg["company_intelligence"], dict)
