from __future__ import annotations

from datetime import date, timedelta
from typing import Iterable

import pandas as pd

from .base import MarketDataProvider, NewsProvider
from .market import COLUMNS as MARKET_COLUMNS
from .news import COLUMNS as NEWS_COLUMNS


class MockNewsProvider(NewsProvider):
    def fetch_news(
        self,
        universe: Iterable[str],
        start_date: date | None = None,
        end_date: date | None = None,
        language: str = "en",
        page_size: int = 100,
    ) -> pd.DataFrame:
        del start_date, language, page_size
        today = end_date or date.today()
        rows = []
        for index, query in enumerate(universe):
            rows.append({
                "provider_id": f"mock-{index}",
                "title": f"{query} market update",
                "description": f"Demonstration article for {query}",
                "content": None,
                "url": f"https://example.invalid/{query.lower()}",
                "image_url": None,
                "source": "Mock dataset",
                "author": "EconPulse Demo",
                "published_at": pd.Timestamp(today).isoformat(),
                "query": query,
            })
        return pd.DataFrame(rows, columns=NEWS_COLUMNS)


class MockMarketDataProvider(MarketDataProvider):
    def fetch_history(
        self,
        symbols: Iterable[str],
        start_date: date,
        end_date: date,
        interval: str = "1d",
    ) -> pd.DataFrame:
        rows = []
        for symbol_index, symbol in enumerate(symbols):
            current = start_date
            close = 100.0 + symbol_index
            while current <= end_date:
                close = round(close * 1.001, 4)
                rows.append({
                    "symbol": symbol.upper(),
                    "date": pd.Timestamp(current).isoformat(),
                    "open": round(close * 0.999, 4),
                    "high": round(close * 1.003, 4),
                    "low": round(close * 0.997, 4),
                    "close": close,
                    "adj_close": close,
                    "volume": 1_000_000 + symbol_index,
                    "interval": interval,
                })
                current += timedelta(days=1)
        return pd.DataFrame(rows, columns=MARKET_COLUMNS)
