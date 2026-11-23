from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date
from typing import Iterable

import pandas as pd


class NewsProvider(ABC):
    @abstractmethod
    def fetch_news(
        self,
        universe: Iterable[str],
        start_date: date | None = None,
        end_date: date | None = None,
        language: str = "en",
        page_size: int = 100,
    ) -> pd.DataFrame:
        """Return a normalized news dataframe."""


class MarketDataProvider(ABC):
    @abstractmethod
    def fetch_history(
        self,
        symbols: Iterable[str],
        start_date: date,
        end_date: date,
        interval: str = "1d",
    ) -> pd.DataFrame:
        """Return a normalized OHLCV dataframe."""
