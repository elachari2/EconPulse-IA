from datetime import date

import pytest
import requests

from econpulse.config import Settings
from econpulse.providers.factory import (
    create_market_provider,
    create_news_provider,
)
from econpulse.providers.http import HTTPClient
from econpulse.providers.mock import MockMarketDataProvider, MockNewsProvider
from econpulse.providers.news import NewsAPIProvider
from econpulse.providers.news import CSVNewsProvider
from econpulse.providers.market import CSVMarketDataProvider


def test_factory_uses_mock_connectors():
    settings = Settings(news_provider="mock", market_provider="mock")

    assert isinstance(create_news_provider(settings), MockNewsProvider)
    assert isinstance(create_market_provider(settings), MockMarketDataProvider)


def test_newsapi_requires_api_key():
    with pytest.raises(ValueError, match="NEWSAPI_API_KEY"):
        NewsAPIProvider("")


def test_mock_news_and_market_return_structured_data():
    news = MockNewsProvider().fetch_news(
        ["Apple"],
        date(2026, 1, 1),
        date(2026, 1, 2),
    )
    market = MockMarketDataProvider().fetch_history(
        ["AAPL"],
        date(2026, 1, 1),
        date(2026, 1, 2),
    )

    assert list(news.columns)
    assert list(market.columns)
    assert len(news) == 1
    assert len(market) == 2


def test_http_client_retries_connection_errors(monkeypatch):
    client = HTTPClient(timeout=0.1, max_retries=2)

    class FailingSession:
        def __init__(self):
            self.calls = 0

        def get(self, *args, **kwargs):
            del args, kwargs
            self.calls += 1
            raise requests.ConnectionError("offline")

    session = FailingSession()
    client.session = session
    monkeypatch.setattr("econpulse.providers.http.time.sleep", lambda _: None)

    with pytest.raises(requests.ConnectionError):
        client.get("https://example.invalid")

    assert session.calls == 2


def test_http_client_handles_http_quota():
    client = HTTPClient(timeout=0.1, max_retries=1)

    class QuotaResponse:
        status_code = 429

        def raise_for_status(self):
            raise AssertionError("quota handling should run first")

    class QuotaSession:
        def get(self, *args, **kwargs):
            del args, kwargs
            return QuotaResponse()

    client.session = QuotaSession()

    with pytest.raises(requests.HTTPError, match="quota"):
        client.get("https://example.invalid")


def test_http_client_accepts_list_json_response():
    client = HTTPClient(timeout=0.1, max_retries=1)

    class ListResponse:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return [{"id": 1, "headline": "Finnhub item"}]

    class ListSession:
        def get(self, *args, **kwargs):
            del args, kwargs
            return ListResponse()

    client.session = ListSession()

    assert client.get("https://example.invalid") == [
        {"id": 1, "headline": "Finnhub item"}
    ]


def test_csv_providers_load_real_demo_dataset(tmp_path):
    dataset_dir = tmp_path
    (dataset_dir / "companies.csv").write_text(
        "ticker,company_name,sector,industry,exchange,country\n"
        "AAPL,Apple Inc.,Technology,Consumer Electronics,NASDAQ,USA\n",
        encoding="utf-8",
    )
    (dataset_dir / "financial_news.csv").write_text(
        "news_id,date,ticker,company_name,sector,headline,source,url,sentiment_label,sentiment_confidence,data_type\n"
        "N1,2026-01-01,AAPL,Apple Inc.,Technology,Apple update,Demo,"
        "https://example.com/a,Positive,0.8,SYNTHETIC\n",
        encoding="utf-8",
    )
    (dataset_dir / "market_prices.csv").write_text(
        "date,ticker,open,high,low,close,volume\n"
        "2026-01-01,AAPL,100,101,99,100.5,1000\n",
        encoding="utf-8",
    )

    news = CSVNewsProvider(dataset_dir).fetch_news(
        ["AAPL"],
        date(2026, 1, 1),
        date(2026, 1, 1),
    )
    market = CSVMarketDataProvider(dataset_dir).fetch_history(
        ["AAPL"],
        date(2026, 1, 1),
        date(2026, 1, 1),
    )

    assert len(news) == 1
    assert news.iloc[0]["provider_id"] == "N1"
    assert len(market) == 1
    assert market.iloc[0]["close"] == 100.5


def test_csv_sample_is_limited_but_full_is_not(tmp_path):
    news_path = tmp_path / "financial_news.csv"
    news_path.write_text(
        "news_id,date,ticker,company_name,sector,headline,source,url,sentiment_label,sentiment_confidence,data_type\n"
        + "".join(
            f"N{i},2026-01-01,AAPL,Apple Inc.,Technology,Update {i},Demo,"
            f"https://example.com/{i},Neutral,0.5,SYNTHETIC\n"
            for i in range(1, 151)
        ),
        encoding="utf-8",
    )
    market_path = tmp_path / "market_prices.csv"
    market_path.write_text(
        "date,ticker,open,high,low,close,volume\n"
        + "".join(
            f"2026-01-{i % 28 + 1:02d},AAPL,100,101,99,100.5,1000\n"
            for i in range(150)
        ),
        encoding="utf-8",
    )

    sample_news = CSVNewsProvider(tmp_path, mode="SAMPLE", sample_size=10).fetch_news(
        ["ALL"], date(2026, 1, 1), date(2026, 1, 31)
    )
    full_news = CSVNewsProvider(tmp_path, mode="FULL").fetch_news(
        ["ALL"], date(2026, 1, 1), date(2026, 1, 31)
    )
    sample_market = CSVMarketDataProvider(tmp_path, mode="SAMPLE", sample_size=10).fetch_history(
        ["ALL"], date(2026, 1, 1), date(2026, 1, 31)
    )
    full_market = CSVMarketDataProvider(tmp_path, mode="FULL").fetch_history(
        ["ALL"], date(2026, 1, 1), date(2026, 1, 31)
    )

    assert len(sample_news) == 10
    assert len(full_news) == 150
    assert len(sample_market) == 10
    assert len(full_market) == 150
