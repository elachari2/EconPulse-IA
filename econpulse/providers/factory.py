from .base import NewsProvider, MarketDataProvider
from .mock import MockNewsProvider, MockMarketDataProvider
from .news import NewsAPIProvider, FinnhubNewsProvider
from .news import CSVNewsProvider
from .market import YFinanceMarketProvider
from .market import CSVMarketDataProvider
from ..config import Settings


def create_news_provider(settings: Settings | None = None) -> NewsProvider:
    settings = settings or Settings.from_env()
    name = settings.news_provider
    if name in {"mock", "demo"}:
        return MockNewsProvider()
    if name == "newsapi":
        return NewsAPIProvider(
            settings.newsapi_api_key or "",
            settings.timeout_seconds,
            settings.max_retries,
        )
    if name == "finnhub":
        return FinnhubNewsProvider(
            settings.finnhub_api_key or "",
            settings.timeout_seconds,
            settings.max_retries,
        )
    if name in {"csv", "dataset"}:
        return CSVNewsProvider(
            settings.dataset_dir,
            settings.dataset_mode,
            settings.dataset_sample_size,
        )
    raise ValueError(
        f"Unknown news provider '{name}'. Use mock, newsapi or finnhub."
    )


def create_market_provider(settings: Settings | None = None) -> MarketDataProvider:
    settings = settings or Settings.from_env()
    name = settings.market_provider
    if name in {"mock", "demo"}:
        return MockMarketDataProvider()
    if name == "yfinance":
        return YFinanceMarketProvider()
    if name in {"csv", "dataset"}:
        return CSVMarketDataProvider(
            settings.dataset_dir,
            settings.dataset_mode,
            settings.dataset_sample_size,
        )
    raise ValueError(
        f"Unknown market provider '{name}'. Use mock or yfinance."
    )
