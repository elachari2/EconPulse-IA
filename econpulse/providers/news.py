from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Iterable

import pandas as pd

from .base import NewsProvider
from .http import HTTPClient


COLUMNS = [
    "provider_id",
    "title",
    "description",
    "content",
    "url",
    "image_url",
    "source",
    "author",
    "published_at",
    "query",
]


class CSVNewsProvider(NewsProvider):
    def __init__(
        self,
        dataset_dir: str | Path,
        mode: str = "FULL",
        sample_size: int = 100,
    ):
        self.dataset_dir = Path(dataset_dir)
        self.mode = mode.upper()
        self.sample_size = sample_size

    def fetch_news(
        self,
        universe: Iterable[str],
        start_date: date | None = None,
        end_date: date | None = None,
        language: str = "en",
        page_size: int = 100,
    ) -> pd.DataFrame:
        del language, page_size
        csv_path = self.dataset_dir / "financial_news.csv"
        if not csv_path.exists():
            raise FileNotFoundError(f"Dataset not found: {csv_path}")
        frame = pd.read_csv(csv_path)
        symbols = {str(symbol).strip().upper() for symbol in universe}
        if "ALL" not in symbols:
            frame = frame[frame["ticker"].astype("string").str.upper().isin(symbols)].copy()
        frame["date"] = pd.to_datetime(frame["date"], utc=True, errors="coerce")
        if start_date:
            frame = frame[frame["date"] >= pd.Timestamp(start_date, tz="UTC")]
        if end_date:
            frame = frame[frame["date"] <= pd.Timestamp(end_date, tz="UTC")]
        if self.mode == "SAMPLE":
            frame = frame.head(max(self.sample_size, 1))
        return pd.DataFrame({
            "provider_id": frame["news_id"],
            "title": frame["headline"],
            "description": frame.get("headline"),
            "content": None,
            "url": frame["url"],
            "image_url": None,
            "source": frame["source"],
            "author": None,
            "published_at": frame["date"].dt.strftime("%Y-%m-%dT00:00:00Z"),
            "query": frame["ticker"],
            "sentiment_label": frame.get("sentiment_label"),
            "sentiment_confidence": frame.get("sentiment_confidence"),
            "data_type": frame.get("data_type"),
        })


class NewsAPIProvider(NewsProvider):
    def __init__(self, api_key: str, timeout: float = 15.0, max_retries: int = 3):
        if not api_key:
            raise ValueError("NEWSAPI_API_KEY is required")
        self.api_key = api_key
        self.client = HTTPClient(timeout, max_retries)

    def fetch_news(
        self,
        universe: Iterable[str],
        start_date: date | None = None,
        end_date: date | None = None,
        language: str = "en",
        page_size: int = 100,
    ) -> pd.DataFrame:
        rows: list[dict] = []
        for query in universe:
            params = {
                "q": query,
                "language": language,
                "pageSize": min(max(page_size, 1), 100),
                "sortBy": "publishedAt",
            }
            if start_date:
                params["from"] = start_date.isoformat()
            if end_date:
                params["to"] = end_date.isoformat()
            payload = self.client.get(
                "https://newsapi.org/v2/everything",
                params=params,
                headers={"X-Api-Key": self.api_key},
            )
            if not isinstance(payload, dict):
                raise ValueError("NewsAPI response must be a JSON object")
            if payload.get("status") != "ok":
                raise RuntimeError(payload.get("message", "NewsAPI returned an error"))
            for article in payload.get("articles", []):
                source = article.get("source") or {}
                rows.append({
                    "provider_id": article.get("url"),
                    "title": article.get("title"),
                    "description": article.get("description"),
                    "content": article.get("content"),
                    "url": article.get("url"),
                    "image_url": article.get("urlToImage"),
                    "source": source.get("name"),
                    "author": article.get("author"),
                    "published_at": article.get("publishedAt"),
                    "query": query,
                })
        return pd.DataFrame(rows, columns=COLUMNS)


class FinnhubNewsProvider(NewsProvider):
    def __init__(self, api_key: str, timeout: float = 15.0, max_retries: int = 3):
        if not api_key:
            raise ValueError("FINNHUB_API_KEY is required")
        self.api_key = api_key
        self.client = HTTPClient(timeout, max_retries)

    def fetch_news(
        self,
        universe: Iterable[str],
        start_date: date | None = None,
        end_date: date | None = None,
        language: str = "en",
        page_size: int = 100,
    ) -> pd.DataFrame:
        del language, page_size
        rows: list[dict] = []
        for symbol in universe:
            payload = self.client.get(
                "https://finnhub.io/api/v1/company-news",
                params={
                    "symbol": symbol,
                    "from": start_date.isoformat() if start_date else date.today().isoformat(),
                    "to": end_date.isoformat() if end_date else date.today().isoformat(),
                },
                headers={"X-Finnhub-Token": self.api_key},
            )
            if not isinstance(payload, list):
                raise ValueError("Finnhub company-news response must be a list")
            for article in payload:
                rows.append({
                    "provider_id": str(article.get("id")) if article.get("id") is not None else article.get("url"),
                    "title": article.get("headline"),
                    "description": article.get("summary"),
                    "content": None,
                    "url": article.get("url"),
                    "image_url": article.get("image"),
                    "source": article.get("source"),
                    "author": None,
                    "published_at": pd.to_datetime(article.get("datetime"), unit="s", utc=True).isoformat()
                    if article.get("datetime") else None,
                    "query": symbol,
                })
        return pd.DataFrame(rows, columns=COLUMNS)
